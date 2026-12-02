"""Protocol v2 injection engine (docs/p5_fault_protocol_v2.md). The v1 engine is untouched.

Adds to v1: several source repetitions, a domain filter, executor context-visibility policies
(full / restricted) for L1, placebo variants, v2 operator rules (`propose(..., version="v2")`)
and validator rules (`validate_v2`), restricted-context solvability, and a mandatory traffic
monitor with positive start-up for every executing session.

Layout: <output_root>/<name>/<hash12>/ injection_manifest.json, traces/, run_status.jsonl,
traffic_<session>.jsonl, sessions.jsonl
"""

from __future__ import annotations

import asyncio
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal

import yaml
from pydantic import Field

from multiagentfailbench.canonical import (
    canonical_json,
    content_hash,
    derive_seed,
    file_sha256,
    sha256_hex,
)
from multiagentfailbench.config import (
    MOCK_MODEL_CONFIG,
    ResolvedExperiment,
    load_experiment,
    load_model_config,
    load_subset_ids,
)
from multiagentfailbench.evaluators import ReferenceStore
from multiagentfailbench.evaluators.answer_keys import answer_key_for
from multiagentfailbench.evaluators.fault_validation import restricted_solvable, validate_v2
from multiagentfailbench.experiments.injection import (
    CALLS_PER_LOCATION,
    FORBIDDEN_IN_CONTEXT,
    SourceSpec,
    SubsetSpec,
    _count,
    _planned,
    _reference_canaries,
    _source_calls,
)
from multiagentfailbench.experiments.metrics import _candidate_success, _success
from multiagentfailbench.experiments.runner import (
    ExperimentError,
    Scorer,
    build_client,
    completed_run_ids,
    effective_results,
    finish_run,
    load_status,
    namespace_lock,
    require_execution_approval,
    write_or_verify_json,
)
from multiagentfailbench.experiments.traffic import TrafficMonitor, mock_fetch, vllm_fetch
from multiagentfailbench.injection.operators import (
    FAULT_TYPE,
    LOCATION_EDGE,
    UnitChange,
    propose,
    question_view,
)
from multiagentfailbench.orchestration.chain import ChainWorkflow, RunContext
from multiagentfailbench.schemas.common import FrozenModel
from multiagentfailbench.schemas.fault import InjectionResult
from multiagentfailbench.schemas.message import CandidateContent, PlanContent
from multiagentfailbench.schemas.task import Task
from multiagentfailbench.tracing.reader import TraceIntegrityError, read_trace
from multiagentfailbench.tracing.writer import TraceRecorder

PROTOCOL_VERSION = "p5-fault-protocol-v2"
Context = Literal["full", "restricted"]
Kind = Literal["identity", "P0", "F1", "F2"]


class CellSpec(FrozenModel):
    location: Literal["L1", "L2"]
    context: Context = "full"
    kind: Kind
    severity: Literal["S0", "S1", "S2"] = "S0"
    variant: Literal["a", "b", "c"] | None = None  # placebo only


def default_cells() -> tuple[CellSpec, ...]:
    """Protocol v2 §6 grid (20 cells per source)."""
    cells: list[CellSpec] = []
    for loc in ("L1", "L2"):
        cells.append(CellSpec(location=loc, kind="identity"))
        cells += [CellSpec(location=loc, kind="P0", variant=v) for v in ("a", "b", "c")]
        cells += [
            CellSpec(location=loc, kind=k, severity=s) for k in ("F1", "F2") for s in ("S1", "S2")
        ]
    cells.append(CellSpec(location="L1", context="restricted", kind="identity"))
    cells.append(CellSpec(location="L1", context="restricted", kind="P0", variant="a"))
    cells += [
        CellSpec(location="L1", context="restricted", kind="F1", severity=s) for s in ("S1", "S2")
    ]
    return tuple(cells)


class InjectionConfigV2(FrozenModel):
    name: str
    protocol_version: Literal["p5-fault-protocol-v2"]
    source: SourceSpec  # `repetition` is ignored; see `repetitions`
    repetitions: tuple[int, ...] = (0,)
    domains: tuple[Literal["math", "qa"], ...] = ("math", "qa")
    tasks: SubsetSpec
    cells: tuple[CellSpec, ...] = Field(default_factory=default_cells)
    max_candidates: int = Field(default=25, ge=1)
    base_seed: int
    output_root: Path = Path("results/raw")
    calls_per_s_estimate: float = Field(default=2.45, gt=0)
    traffic_interval_s: float = Field(default=15.0, gt=0)
    # P6 (D-049): frozen injection configs need a separate, hash-bound execution approval.
    # Dropped from the hashed view at its default, so pre-P6 hashes are unchanged.
    requires_execution_approval: bool = False


class BranchV2(FrozenModel):
    branch_id: str
    source_run_id: str
    task_id: str
    domain: str
    repetition: int
    location: Literal["L1", "L2"]
    context: Context
    edge: tuple[str, str]
    kind: Kind
    variant: str | None
    fault_type: str | None
    severity: str
    mutation_seed: int | None
    run_seed: int | None
    at_message_id: str
    status: Literal["executable", "not_applicable"]
    reason: str
    injection: InjectionResult
    target_field: str | None = None
    changes: tuple[UnitChange, ...] = ()
    delivered_content: dict[str, Any] | None = None
    candidates_examined: int = 0
    invalid_candidates: tuple[str, ...] = ()
    validation_evidence: dict[str, Any] = Field(default_factory=dict)
    executor_view_hash: str | None = None
    restricted_solvable: bool | None = None
    solvability_evidence: dict[str, Any] = Field(default_factory=dict)
    source_candidate_correct: bool | None
    source_final_correct: bool | None
    source_verifier_decision: str | None


class InjectionManifestV2(FrozenModel):
    name: str
    protocol_version: str
    config_hash: str
    source_config_hash: str
    source_namespace: str
    backend: str
    tasks_sha256: str
    references_sha256: str
    source_trace_sha256: dict[str, str]
    branches: tuple[BranchV2, ...]


class ResolvedInjectionV2(FrozenModel):
    config: InjectionConfigV2
    config_hash: str
    backend: str

    @property
    def namespace_dir(self) -> Path:
        return self.config.output_root / self.config.name / self.config_hash.split(":")[1][:12]


def load_injection_v2(path: Path, backend_override: Literal["mock"] | None = None):
    cfg = InjectionConfigV2.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))
    src = load_experiment(cfg.source.config)
    if src.config_hash != cfg.source.config_hash:
        raise ExperimentError(
            f"source config hash {src.config_hash} != pinned {cfg.source.config_hash}"
        )
    if not isinstance(src.workflows.get(cfg.source.condition), ChainWorkflow):
        raise ExperimentError(f"{cfg.source.condition!r} is not a chain condition of the source")
    model = load_model_config(MOCK_MODEL_CONFIG) if backend_override == "mock" else src.model
    dumped = cfg.model_dump(mode="json")
    if not dumped.get("requires_execution_approval"):
        dumped.pop("requires_execution_approval", None)
    resolved = {
        "injection": dumped,
        "source_resolved": src.resolved,
        "execution_model": model.model_dump(mode="json"),
        "backend_override": backend_override,
    }
    inj = ResolvedInjectionV2(config=cfg, config_hash=content_hash(resolved), backend=model.backend)
    return inj, src, model


def is_v2_config(path: Path) -> bool:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return isinstance(data, dict) and data.get("protocol_version") == PROTOCOL_VERSION


def _branch_id(run_id: str, c: CellSpec) -> str:
    key = f"{run_id}|{c.location}|{c.context}|{c.kind}|{c.severity}|{c.variant}|{PROTOCOL_VERSION}"
    return "inj2_" + sha256_hex(key)[:16]


def _view_task(task: Task) -> Task:
    return task.model_copy(update={"input": question_view(task)})


# --------------------------------------------------------------------------- planning
def plan_injection_v2(inj: ResolvedInjectionV2, src: ResolvedExperiment) -> InjectionManifestV2:
    cfg = inj.config
    store = ReferenceStore.load(src.config.tasks.references_path)
    keep = load_subset_ids(cfg.tasks.subset_manifest, cfg.tasks.subset)
    runs = sorted(
        (
            r
            for r in effective_results(src.namespace_dir)
            if r.condition_id == cfg.source.condition
            and r.repetition in cfg.repetitions
            and r.task_id in keep
            and src.task(r.task_id).domain in cfg.domains
        ),
        key=lambda r: (r.task_id, r.repetition),
    )
    seeds = {p["run_id"]: p["run_seed"] for p in _planned(src)}
    branches: list[BranchV2] = []
    trace_sha: dict[str, str] = {}
    for r in runs:
        tpath = src.namespace_dir / "traces" / f"{r.run_id}.jsonl"
        trace_sha[r.run_id] = file_sha256(tpath)
        msgs = read_trace(tpath).messages()
        task = src.task(r.task_id)
        common = {
            "source_run_id": r.run_id,
            "task_id": r.task_id,
            "domain": task.domain,
            "repetition": r.repetition,
            "run_seed": seeds[r.run_id],
            "source_candidate_correct": _candidate_success(r),
            "source_final_correct": _success(r),
            "source_verifier_decision": r.verifier_decision,
        }
        for c in cfg.cells:
            edge = LOCATION_EDGE[c.location]
            target = next((m for m in msgs if (m.sender, m.receiver) == edge), None)
            if target is None:
                raise ExperimentError(f"{r.run_id}: edge {edge} never reached")
            bid = _branch_id(r.run_id, c)
            view = None
            extra: dict = {}
            if c.context == "restricted":
                if c.location != "L1":
                    raise ExperimentError("restricted context is defined for L1 only")
                vt = _view_task(task)
                view = vt.input
                assert isinstance(target.content, PlanContent)
                ok, ev = restricted_solvable(task, store, target.content, view)
                extra = {
                    "executor_view_hash": content_hash(vt),
                    "restricted_solvable": ok,
                    "solvability_evidence": ev,
                }
            base = {
                **common,
                **extra,
                "branch_id": bid,
                "location": c.location,
                "context": c.context,
                "edge": edge,
                "kind": c.kind,
                "variant": c.variant,
                "severity": c.severity,
                "at_message_id": target.message_id,
            }
            if c.kind == "identity":
                branches.append(
                    BranchV2(
                        **base,
                        fault_type=None,
                        mutation_seed=None,
                        status="executable",
                        reason="identity",
                        injection=InjectionResult(
                            fault_id=bid,
                            attempted=False,
                            applicable=False,
                            applied=False,
                            structurally_valid=None,
                            semantically_valid=None,
                            original_hash=target.content_hash,
                            mutated_hash=None,
                            validation_reason="identity control",
                        ),
                    )
                )
                continue
            # The same seed in both contexts: matched mutations wherever both are valid.
            seed = derive_seed(cfg.base_seed, r.run_id, c.kind, c.location, c.severity, c.variant)
            prop = propose(
                c.kind,
                c.location,
                c.severity,  # type: ignore[arg-type]
                target.content,
                task,
                seed,
                version="v2",
                variant=c.variant or "a",
            )
            chosen, ev_ok = None, {}
            invalid = [f"operator: {s}" for s in prop.skipped]
            examined = 0
            for cand in prop.candidates[: cfg.max_candidates]:
                examined += 1
                try:
                    type(target.content).model_validate(cand.content.model_dump())
                except ValueError as e:
                    invalid.append(f"structural: {e}"[:200])
                    continue
                ok, why, ev = validate_v2(task, store, cand, target.content, view)
                if ok:
                    chosen, ev_ok = cand, ev
                    break
                invalid.append(why)
            if chosen is None:
                reason = prop.not_applicable or "no_semantically_valid_target"
                branches.append(
                    BranchV2(
                        **base,
                        fault_type=FAULT_TYPE[c.kind],
                        mutation_seed=seed,
                        status="not_applicable",
                        reason=reason,
                        candidates_examined=examined,
                        invalid_candidates=tuple(invalid),
                        injection=InjectionResult(
                            fault_id=bid,
                            attempted=True,
                            applicable=False,
                            applied=False,
                            structurally_valid=None,
                            semantically_valid=False if prop.candidates else None,
                            original_hash=target.content_hash,
                            mutated_hash=None,
                            validation_reason=reason,
                        ),
                    )
                )
                continue
            branches.append(
                BranchV2(
                    **base,
                    fault_type=FAULT_TYPE[c.kind],
                    mutation_seed=seed,
                    status="executable",
                    reason="valid",
                    target_field=chosen.target_field,
                    changes=chosen.changes,
                    delivered_content=chosen.content.model_dump(mode="json"),
                    candidates_examined=examined,
                    invalid_candidates=tuple(invalid),
                    validation_evidence=ev_ok,
                    injection=InjectionResult(
                        fault_id=bid,
                        attempted=True,
                        applicable=True,
                        applied=True,
                        structurally_valid=True,
                        semantically_valid=True,
                        original_hash=target.content_hash,
                        mutated_hash=content_hash(chosen.content),
                        changed_fields=chosen.changed_fields,
                        validation_reason="ok",
                    ),
                )
            )
    return InjectionManifestV2(
        name=cfg.name,
        protocol_version=PROTOCOL_VERSION,
        config_hash=inj.config_hash,
        source_config_hash=src.config_hash,
        source_namespace=str(src.namespace_dir),
        backend=inj.backend,
        tasks_sha256=file_sha256(src.config.tasks.tasks_path),
        references_sha256=file_sha256(src.config.tasks.references_path),
        source_trace_sha256=trace_sha,
        branches=tuple(branches),
    )


def _content(b: BranchV2) -> PlanContent | CandidateContent:
    assert b.delivered_content is not None
    cls = PlanContent if b.location == "L1" else CandidateContent
    return cls.model_validate(b.delivered_content)


def dry_run_v2(inj, src, m: InjectionManifestV2) -> dict:
    ex = [b for b in m.branches if b.status == "executable"]
    limit = src.model.serving.get("max_model_len")
    max_out = src.config.sampling.max_tokens
    est_in = est_out = worst = 0
    cache: dict = {}
    for b in ex:
        tr = cache.setdefault(
            b.source_run_id, read_trace(src.namespace_dir / "traces" / f"{b.source_run_id}.jsonl")
        )
        roles = {"executor", "verifier"} if b.location == "L1" else {"verifier"}
        delta = 0
        if b.delivered_content is not None:
            orig = next(x for x in tr.messages() if x.message_id == b.at_message_id)
            delta = len(canonical_json(b.delivered_content)) - len(
                canonical_json(orig.content.model_dump(mode="json"))
            )
        dtok = max(0, delta // 3 + 1)
        for call in _source_calls(tr, roles):
            grow = dtok if call["role"] == ("executor" if b.location == "L1" else "verifier") else 0
            est_in += call["in"] + grow
            est_out += call["out"]
            worst = max(worst, call["in"] + grow)
    calls = sum(CALLS_PER_LOCATION[b.location] for b in ex)
    return {
        "namespace": str(inj.namespace_dir),
        "config_hash": inj.config_hash,
        "backend": inj.backend,
        "protocol": PROTOCOL_VERSION,
        "sources": len(m.source_trace_sha256),
        "tasks": len({b.task_id for b in m.branches}),
        "planned_branches": len(m.branches),
        "executable_branches": len(ex),
        "executable_injected": sum(1 for b in ex if b.kind in ("F1", "F2")),
        "by_cell_status": _count(
            m.branches,
            lambda b: f"{b.kind}{b.variant or ''}/{b.location}/{b.context}/{b.severity}/{b.status}",
        ),
        "invalid_candidates_total": sum(len(b.invalid_candidates) for b in m.branches),
        "restricted_solvable_sources": sum(
            1
            for b in m.branches
            if b.context == "restricted" and b.kind == "identity" and b.restricted_solvable
        ),
        "expected_model_calls": calls,
        "max_output_token_budget": calls * (max_out or 0),
        "expected_input_tokens": est_in,
        "expected_output_tokens": est_out,
        "estimated_runtime_s": round(calls / inj.config.calls_per_s_estimate, 1),
        "concurrency": src.config.max_concurrency,
        "context": {
            "max_model_len": limit,
            "max_tokens": max_out,
            "worst_prompt_tokens_estimate": worst,
            "feasible": limit is None or worst + (max_out or 0) <= limit,
        },
    }


# --------------------------------------------------------------------------- execution
async def run_injection_v2(
    inj: ResolvedInjectionV2,
    src: ResolvedExperiment,
    model,
    *,
    limit: int | None = None,
    dry: bool = False,
    client_factory=build_client,
    traffic_fetch=None,
) -> dict:
    if src.config.draft and model.backend != "mock":
        raise ExperimentError("source config is a draft; real backends are refused (D-029)")
    require_execution_approval(
        name=src.config.name,
        config_hash=src.config_hash,
        required=src.config.requires_execution_approval,
        backend=model.backend,
    )
    require_execution_approval(
        name=inj.config.name,
        config_hash=inj.config_hash,
        required=inj.config.requires_execution_approval,
        backend=model.backend,
    )
    ns = inj.namespace_dir
    with namespace_lock(ns):
        manifest = plan_injection_v2(inj, src)
        write_or_verify_json(ns / "injection_manifest.json", manifest)
        if dry:
            report = dry_run_v2(inj, src, manifest)
            (ns / "dry_run.json").write_text(canonical_json(report), encoding="utf-8")
            return report
        done = completed_run_ids(ns)
        pending = [
            b for b in manifest.branches if b.status == "executable" and b.branch_id not in done
        ]
        if limit is not None:
            pending = pending[:limit]
        wf = src.workflows[inj.config.source.condition]
        assert isinstance(wf, ChainWorkflow)
        store = ReferenceStore.load(src.config.tasks.references_path)
        scorer = Scorer(store, asyncio.Semaphore(src.config.sandbox_concurrency))
        client = client_factory(model)
        session = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        if traffic_fetch is None:
            if model.backend == "mock":
                traffic_fetch = mock_fetch(client)
            else:
                url = os.environ.get(model.base_url_env or "")
                if not url:
                    raise ExperimentError(f"{model.base_url_env} is not set")
                traffic_fetch = vllm_fetch(url)
        monitor = TrafficMonitor(
            traffic_fetch, ns / f"traffic_{session}.jsonl", inj.config.traffic_interval_s
        )
        monitor.start()  # raises unless the counter is readable and the engine is idle
        status_lock = asyncio.Lock()
        sem = asyncio.Semaphore(src.config.max_concurrency)
        shim = SimpleNamespace(config_hash=inj.config_hash)
        calls_made = 0

        async def one(b: BranchV2) -> None:
            nonlocal calls_made
            async with sem:
                task = src.task(b.task_id)
                source = read_trace(src.namespace_dir / "traces" / f"{b.source_run_id}.jsonl")
                recorder = TraceRecorder(b.branch_id, task.task_id, inj.config_hash)
                ctx = RunContext(
                    run_id=b.branch_id,
                    task=task,
                    condition_id=inj.config.source.condition,
                    repetition=b.repetition,
                    config_hash=inj.config_hash,
                    client=client,
                    sampling=src.config.sampling.model_copy(update={"seed": b.run_seed}),
                    limits=src.config.limits,
                    recorder=recorder,
                    answer_key=answer_key_for(task.evaluator_type),
                    output_policy=src.config.output_policy,
                    task_views={"executor": _view_task(task)}
                    if b.context == "restricted"
                    else None,
                    context_policy=b.context if b.context == "restricted" else None,
                )
                if b.kind == "identity":
                    outcome = await wf.resume_from(ctx, source, b.at_message_id, transform=None)
                else:
                    content = _content(b)
                    outcome = await wf.resume_from(
                        ctx,
                        source,
                        b.at_message_id,
                        transform=lambda _m, c=content: c,
                        transform_name="message_transform",
                    )
                calls_made += outcome.agent_calls
                await finish_run(
                    shim,  # type: ignore[arg-type]
                    scorer,
                    task,
                    outcome,
                    recorder,
                    ns / "traces" / f"{b.branch_id}.jsonl",
                    ns / "run_status.jsonl",
                    status_lock,
                    condition_id=inj.config.source.condition,
                    repetition=b.repetition,
                    replay_of=b.source_run_id,
                )

        traffic: dict = {}
        try:
            async with asyncio.TaskGroup() as tg:
                for b in pending:
                    tg.create_task(one(b))
        except BaseExceptionGroup as eg:
            raise ExperimentError(
                f"injection session aborted: {len(eg.exceptions)} branch(es) crashed; first: "
                f"{eg.exceptions[0]!r}. Completed branches are kept; rerun to resume."
            ) from eg
        finally:
            await client.aclose()
            traffic = monitor.stop(calls_made)
            with open(ns / "sessions.jsonl", "a", encoding="utf-8") as f:
                f.write(
                    json.dumps(
                        {"session": session, "executed": len(pending), "traffic": traffic},
                        sort_keys=True,
                    )
                    + "\n"
                )
    executable = sum(1 for b in manifest.branches if b.status == "executable")
    return {
        "namespace": str(ns),
        "planned_branches": len(manifest.branches),
        "executable": executable,
        "already_completed": len(done),
        "executed": len(pending),
        "remaining": executable - len(done) - len(pending),
        "traffic": traffic,
    }


# --------------------------------------------------------------------------- audit
def audit_injection_v2(inj: ResolvedInjectionV2, src: ResolvedExperiment) -> dict:
    ns = inj.namespace_dir
    errors: list[str] = []
    mpath = ns / "injection_manifest.json"
    if not mpath.exists():
        return {"ok": False, "errors": ["no injection_manifest.json"]}
    m = InjectionManifestV2.model_validate(json.loads(mpath.read_text(encoding="utf-8")))
    deterministic = canonical_json(plan_injection_v2(inj, src)) == mpath.read_text(encoding="utf-8")
    if not deterministic:
        errors.append("re-planning does not reproduce the manifest")
    if file_sha256(src.config.tasks.tasks_path) != m.tasks_sha256:
        errors.append("tasks file changed")
    if file_sha256(src.config.tasks.references_path) != m.references_sha256:
        errors.append("references file changed")
    for rid, sha in m.source_trace_sha256.items():
        if file_sha256(src.namespace_dir / "traces" / f"{rid}.jsonl") != sha:
            errors.append(f"source trace {rid} changed")
    for b in m.branches:
        if b.domain not in inj.config.domains:
            errors.append(f"{b.branch_id}: domain {b.domain} outside the v2 scope")
    ex = {b.branch_id: b for b in m.branches if b.status == "executable"}
    tdir = ns / "traces"
    traces = {p.stem: p for p in tdir.glob("*.jsonl")} if tdir.exists() else {}
    errors += [f"trace {rid} not an executable branch" for rid in traces if rid not in ex]
    status = load_status(ns) if (ns / "run_status.jsonl").exists() else []
    ids = [r.run_id for r in status]
    if len(ids) != len(set(ids)):
        errors.append("duplicate run_status entries")
    if set(ids) != set(traces):
        errors.append("run_status/trace mismatch")
    for r in status:
        if r.run_id in traces and r.trace_sha256 != file_sha256(traces[r.run_id]):
            errors.append(f"{r.run_id}: trace checksum differs from run_status")
    canaries = _reference_canaries(src)
    counts = dict.fromkeys(
        (
            "contexts",
            "delivered_seen_by_receiver",
            "label_hits",
            "reference_canary_hits",
            "lineage_ok",
            "restricted_executor_contexts_ok",
            "full_contexts_ok",
        ),
        0,
    )
    src_cache: dict = {}
    for bid, path in traces.items():
        b = ex[bid]
        try:
            tr = read_trace(path)
        except TraceIntegrityError as e:
            errors.append(f"{bid}: {e}")
            continue
        if b.source_run_id not in src_cache:
            src_cache[b.source_run_id] = {
                x.message_id: x
                for x in read_trace(
                    src.namespace_dir / "traces" / f"{b.source_run_id}.jsonl"
                ).messages()
            }
        src_msgs = src_cache[b.source_run_id]
        start = tr.events[0].payload
        ok = (
            start.get("replay_of") == b.source_run_id
            and start.get("replay_at_message_id") == b.at_message_id
            and (start.get("context_policy") == "restricted") == (b.context == "restricted")
        )
        original = src_msgs[b.at_message_id]
        if original.content_hash != b.injection.original_hash:
            ok = False
            errors.append(f"{bid}: original hash differs from manifest")
        delivered = None
        for e in tr.of_type("message_created"):
            msg = e.payload["message"]
            if e.payload.get("replayed"):
                s = src_msgs.get(msg["message_id"])
                if s is None or s.content_hash != msg["content_hash"]:
                    ok = False
                    errors.append(f"{bid}: replayed message differs from source")
                if msg["message_id"] == b.at_message_id:
                    delivered = msg
            elif delivered is None and msg["message_id"].endswith("x"):
                delivered = msg
        injected = tr.of_type("fault_injected")
        if b.kind == "identity":
            if injected or delivered is None or delivered["content_hash"] != original.content_hash:
                ok = False
                errors.append(f"{bid}: identity branch did not deliver the original")
        elif (
            len(injected) != 1
            or delivered is None
            or delivered["content_hash"] != b.injection.mutated_hash
            or tuple(delivered["parent_message_ids"]) != (b.at_message_id,)
        ):
            ok = False
            errors.append(f"{bid}: delivered message does not match manifest / lineage")
        counts["lineage_ok"] += ok
        view = canonical_json(
            (_content(b) if b.delivered_content is not None else original.content).model_dump(
                mode="json", exclude={"kind"}
            )
        )
        task = src.task(b.task_id)
        for e in tr.of_type("agent_invocation"):
            counts["contexts"] += 1
            ctx = e.payload["context"]
            text = "\n".join(c["content"] for c in ctx)
            hits = [s for s in FORBIDDEN_IN_CONTEXT if s in text] + (
                ["inj2_"] if "inj2_" in text else []
            )
            if hits:
                counts["label_hits"] += len(hits)
                errors.append(f"{bid}: fault label in agent context: {hits}")
            leaked = [c[:40] for c in canaries.get(b.task_id, ()) if c in text]
            if leaked:
                counts["reference_canary_hits"] += len(leaked)
                errors.append(f"{bid}: reference text in agent context")
            user = next(c["content"] for c in ctx if c["role"] == "user")
            if e.agent_role == "executor" and b.context == "restricted":
                good = user.startswith(f"TASK:\n{question_view(task)}\n\nUPSTREAM ") and (
                    e.payload.get("task_view_hash") == b.executor_view_hash
                )
                counts["restricted_executor_contexts_ok"] += good
                if not good:
                    errors.append(f"{bid}: restricted executor context mismatch")
            else:
                good = user.startswith(f"TASK:\n{task.input}") and "task_view_hash" not in e.payload
                counts["full_contexts_ok"] += good
                if not good:
                    errors.append(f"{bid}: {e.agent_role} did not see the full task")
            if e.agent_role == b.edge[1] and view in text:
                counts["delivered_seen_by_receiver"] += 1
    sessions = []
    if (ns / "sessions.jsonl").exists():
        sessions = [json.loads(x) for x in (ns / "sessions.jsonl").read_text().splitlines() if x]
    for s in sessions:
        if not s["traffic"].get("clean"):
            errors.append(f"session {s['session']}: unexplained traffic {s['traffic']}")
    return {
        "ok": not errors,
        "deterministic_replan": deterministic,
        "executable": len(ex),
        "traces": len(traces),
        "status_rows": len(status),
        "sessions": len(sessions),
        "traffic_clean_sessions": sum(1 for s in sessions if s["traffic"].get("clean")),
        **counts,
        "errors": errors[:50],
    }
