"""P8 exploratory branches over frozen B3 source traces (D-054). Not part of the P7 study.

Two uses of `ChainWorkflow.resume_from`:
- **Recovery actions** with a *fresh* seed and unchanged content: REVERIFY re-runs the verifier on
  the source candidate (L2, 1 call); RETRY_EXECUTOR re-runs executor + verifier from the source
  plan (L1, 2 calls). (REPLAN = an independent B3 repetition; it comes from the source config.)
- **Measurement controls** with the *source* seed: identity replay, P0a (frozen v2 operator,
  imported unchanged) and P0d, a new line-break placebo defined here (frozen operator files are
  not edited). Validity for placebos: every eligible field is equal after whitespace collapse and
  the content hash differs; otherwise the branch is not applicable.

Agents never see cell labels. Outputs go to results/raw/<name>/<hash12>/ with an immutable branch
manifest, per-branch traces, run_status.jsonl, sessions.jsonl and a traffic log.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

import yaml
from pydantic import Field

from multiagentfailbench.canonical import canonical_json, content_hash, derive_seed, sha256_hex
from multiagentfailbench.config import (
    MOCK_MODEL_CONFIG,
    ResolvedExperiment,
    load_experiment,
    load_model_config,
)
from multiagentfailbench.evaluators import ReferenceStore
from multiagentfailbench.evaluators.answer_keys import answer_key_for
from multiagentfailbench.experiments.injection import _planned
from multiagentfailbench.experiments.runner import (
    ExperimentError,
    Scorer,
    build_client,
    completed_run_ids,
    effective_results,
    finish_run,
    namespace_lock,
)
from multiagentfailbench.experiments.traffic import TrafficMonitor, mock_fetch, vllm_fetch
from multiagentfailbench.injection.operators import LOCATION_EDGE, _placebo_fields, placebo
from multiagentfailbench.orchestration.chain import ChainWorkflow, RunContext
from multiagentfailbench.schemas.common import FrozenModel
from multiagentfailbench.schemas.message import CandidateContent, PlanContent
from multiagentfailbench.tracing.reader import read_trace
from multiagentfailbench.tracing.writer import TraceRecorder

_SENT_END = re.compile(r"(?<=[.!?;:]) (?=\S)")


class P8Cell(FrozenModel):
    id: str
    location: Literal["L1", "L2"]
    transform: Literal["identity", "P0a", "P0d"]
    seed_mode: Literal["source", "fresh"]


class P8SourceSpec(FrozenModel):
    config: Path
    config_hash: str
    condition: str


class P8BranchConfig(FrozenModel):
    name: str
    source: P8SourceSpec
    repetitions: tuple[int, ...]
    cells: tuple[P8Cell, ...]
    base_seed: int
    output_root: Path = Path("results/raw")
    traffic_interval_s: float = Field(default=15.0, gt=0)
    # P10 (D-058): run the downstream agents on a different model (e.g. a cross-model verifier on
    # frozen upstream messages). Dropped from the hashed view when unset (P8 hashes unchanged).
    execution_model: Path | None = None
    # P11 (D-063): downstream agents use this prompt set (e.g. a strengthened verifier on the
    # identical frozen candidate). Dropped from the hashed view when unset (P8/P10 unchanged).
    execution_prompt_set: str | None = None


def linebreak_placebo(c: PlanContent | CandidateContent, task) -> PlanContent | CandidateContent:
    """P0d: a line break replaces the space after sentence or clause punctuation."""
    upd = {}
    for k in _placebo_fields(c, task):
        v = getattr(c, k)
        upd[k] = (
            tuple(_SENT_END.sub("\n", s) for s in v)
            if isinstance(v, tuple)
            else _SENT_END.sub("\n", v)
        )
    return c.model_copy(update=upd)


def _collapse(v):
    return tuple(" ".join(s.split()) for s in v) if isinstance(v, tuple) else " ".join(v.split())


def placebo_valid(orig, new) -> bool:
    if content_hash(orig) == content_hash(new):
        return False
    d0, d1 = orig.model_dump(), new.model_dump()
    for k in d0:
        a, b = d0[k], d1[k]
        if isinstance(a, str | list | tuple) and not isinstance(a, dict):
            a2 = _collapse(tuple(a) if isinstance(a, list) else a)
            b2 = _collapse(tuple(b) if isinstance(b, list) else b)
            if a2 != b2:
                return False
        elif a != b:
            return False
    return True


def load_p8_branches(path: Path, backend_override: Literal["mock"] | None = None):
    cfg = P8BranchConfig.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))
    src = load_experiment(cfg.source.config, backend_override)
    if backend_override is None and src.config_hash != cfg.source.config_hash:
        raise ExperimentError(f"source hash {src.config_hash} != pinned {cfg.source.config_hash}")
    if backend_override == "mock":
        model = load_model_config(MOCK_MODEL_CONFIG)
    elif cfg.execution_model is not None:
        model = load_model_config(cfg.execution_model)
    else:
        model = src.model
    dumped = cfg.model_dump(mode="json")
    for k in ("execution_model", "execution_prompt_set"):
        if dumped.get(k) is None:
            dumped.pop(k, None)
    if cfg.execution_prompt_set is not None:
        from multiagentfailbench.agents.base import PROMPT_SETS

        dumped["execution_prompt_hashes"] = {
            r: a.prompt_hash for r, a in PROMPT_SETS[cfg.execution_prompt_set].specs.items()
        }
    resolved = {
        "p8_branches": dumped,
        "source_resolved": src.resolved,
        "execution_model": model.model_dump(mode="json"),
        "backend_override": backend_override,
    }
    h = content_hash(resolved)
    ns = cfg.output_root / cfg.name / h.split(":")[1][:12]
    return SimpleNamespace(config=cfg, config_hash=h, namespace_dir=ns), src, model


def plan_p8(p8, src: ResolvedExperiment) -> list[dict]:
    cfg: P8BranchConfig = p8.config
    seeds = {p["run_id"]: p["run_seed"] for p in _planned(src)}
    runs = sorted(
        (
            r
            for r in effective_results(src.namespace_dir)
            if r.condition_id == cfg.source.condition and r.repetition in cfg.repetitions
        ),
        key=lambda r: (r.task_id, r.repetition),
    )
    out = []
    for r in runs:
        msgs = read_trace(src.namespace_dir / "traces" / f"{r.run_id}.jsonl").messages()
        task = src.task(r.task_id)
        for c in cfg.cells:
            bid = "p8b_" + sha256_hex(f"{r.run_id}|{c.id}")[:16]
            edge = LOCATION_EDGE[c.location]
            target = next((m for m in msgs if (m.sender, m.receiver) == edge), None)
            row = {
                "branch_id": bid,
                "cell": c.id,
                "location": c.location,
                "transform": c.transform,
                "seed_mode": c.seed_mode,
                "source_run_id": r.run_id,
                "task_id": r.task_id,
                "domain": task.domain,
                "repetition": r.repetition,
                "run_seed": seeds[r.run_id]
                if c.seed_mode == "source"
                else derive_seed(cfg.base_seed, r.run_id, c.id),
                "at_message_id": None,
                "status": "not_applicable",
                "reason": "",
                "delivered_content": None,
            }
            if target is None:
                row["reason"] = f"edge {edge} not reached"
                out.append(row)
                continue
            row["at_message_id"] = target.message_id
            if c.transform == "identity":
                row["status"] = "executable"
            else:
                if c.transform == "P0a":
                    prop = placebo(target.content, task, c.location, "a", 0)
                    new = prop.candidates[0].content if prop.candidates else None
                else:
                    new = linebreak_placebo(target.content, task)
                if new is not None and placebo_valid(target.content, new):
                    row["status"] = "executable"
                    row["delivered_content"] = new.model_dump(mode="json")
                else:
                    row["reason"] = "placebo: no valid meaning-preserving change"
            out.append(row)
    return out


def _content(row: dict) -> PlanContent | CandidateContent:
    if row["location"] == "L1":
        return PlanContent.model_validate(row["delivered_content"])
    return CandidateContent.model_validate(row["delivered_content"])


async def run_p8_branches(
    p8, src: ResolvedExperiment, model, *, dry: bool = False, limit: int | None = None
) -> dict:
    ns: Path = p8.namespace_dir
    with namespace_lock(ns):
        plan = plan_p8(p8, src)
        _write_once(ns / "branch_manifest.json", p8.config_hash, plan)
        execu = [b for b in plan if b["status"] == "executable"]
        calls_per = {"L1": 2, "L2": 1}
        if dry:
            rep = {
                "planned": len(plan),
                "executable": len(execu),
                "calls": sum(calls_per[b["location"]] for b in execu),
                "by_cell": {
                    c.id: sum(1 for b in execu if b["cell"] == c.id) for c in p8.config.cells
                },
            }
            (ns / "dry_run.json").write_text(json.dumps(rep, indent=1, sort_keys=True) + "\n")
            return rep
        done = completed_run_ids(ns)
        pending = [b for b in execu if b["branch_id"] not in done]
        if limit is not None:
            pending = pending[:limit]
        wf = src.workflows[p8.config.source.condition]
        if p8.config.execution_prompt_set is not None:
            from multiagentfailbench.agents.base import default_agents
            from multiagentfailbench.config import build_workflow

            cond = next(c for c in src.config.conditions if c.id == p8.config.source.condition)
            wf = build_workflow(cond, default_agents(p8.config.execution_prompt_set))
        assert isinstance(wf, ChainWorkflow)
        store = ReferenceStore.load(src.config.tasks.references_path)
        scorer = Scorer(store, asyncio.Semaphore(src.config.sandbox_concurrency))
        client = build_client(model)
        if model.backend == "mock":
            fetch = mock_fetch(client)
        else:
            url = os.environ.get(model.base_url_env or "")
            if not url:
                raise ExperimentError(f"{model.base_url_env} is not set")
            fetch = vllm_fetch(url)
        session = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        mon = TrafficMonitor(fetch, ns / f"traffic_{session}.jsonl", p8.config.traffic_interval_s)
        mon.start()
        lock = asyncio.Lock()
        sem = asyncio.Semaphore(src.config.max_concurrency)
        shim = SimpleNamespace(config_hash=p8.config_hash)
        calls = 0

        async def one(b: dict) -> None:
            nonlocal calls
            async with sem:
                task = src.task(b["task_id"])
                source = read_trace(src.namespace_dir / "traces" / f"{b['source_run_id']}.jsonl")
                rec = TraceRecorder(b["branch_id"], task.task_id, p8.config_hash)
                ctx = RunContext(
                    run_id=b["branch_id"],
                    task=task,
                    condition_id=p8.config.source.condition,
                    repetition=b["repetition"],
                    config_hash=p8.config_hash,
                    client=client,
                    sampling=src.config.sampling.model_copy(update={"seed": b["run_seed"]}),
                    limits=src.config.limits,
                    recorder=rec,
                    answer_key=answer_key_for(task.evaluator_type),
                    output_policy=src.config.output_policy,
                )
                if b["transform"] == "identity":
                    out = await wf.resume_from(ctx, source, b["at_message_id"], transform=None)
                else:
                    content = _content(b)
                    out = await wf.resume_from(
                        ctx,
                        source,
                        b["at_message_id"],
                        transform=lambda _m, c=content: c,
                        transform_name="message_transform",
                    )
                calls += out.agent_calls
                await finish_run(
                    shim,  # type: ignore[arg-type]
                    scorer,
                    task,
                    out,
                    rec,
                    ns / "traces" / f"{b['branch_id']}.jsonl",
                    ns / "run_status.jsonl",
                    lock,
                    condition_id=p8.config.source.condition,
                    repetition=b["repetition"],
                    replay_of=b["source_run_id"],
                )

        traffic: dict = {}
        try:
            async with asyncio.TaskGroup() as tg:
                for b in pending:
                    tg.create_task(one(b))
        finally:
            await client.aclose()
            traffic = mon.stop(calls)
            with open(ns / "sessions.jsonl", "a", encoding="utf-8") as f:
                f.write(
                    json.dumps(
                        {"session": session, "executed": len(pending), "traffic": traffic},
                        sort_keys=True,
                    )
                    + "\n"
                )
        return {"executed": len(pending), "calls": calls, "traffic": traffic}


def _write_once(path: Path, config_hash: str, plan: list[dict]) -> None:
    text = canonical_json({"config_hash": config_hash, "branches": plan})
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_text(encoding="utf-8") != text:
            raise ExperimentError(f"{path} exists with different content (manifest is immutable)")
        return
    path.write_text(text, encoding="utf-8")
