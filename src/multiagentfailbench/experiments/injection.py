"""P4 fault-injection branches over frozen E0 traces (docs/p4_fault_protocol.md).

Plan (no model calls): for each source run (E0 B3, given subset and repetition) and location
(L1 planner->executor, L2 executor->verifier), build an identity branch, a P0 placebo branch and
F1/F2 x S1/S2 branches. Operators propose candidates (reference-free); the evaluator-side
validator accepts the first semantically valid one in seed order. The complete branch manifest,
including non-applicable and invalid outcomes, is written once and is immutable.

Execute: every executable branch re-runs the downstream agents through
`ChainWorkflow.resume_from` with the source run seed (matched downstream call seeds), the
delivered message replacing the original on its edge. Model, prompts, sampling, output policy,
workflow and limits come unchanged from the source experiment, whose config hash is pinned.

Layout: <output_root>/<name>/<hash12>/
    injection_manifest.json   plan (immutable)
    traces/<branch_id>.jsonl, run_status.jsonl
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal

import yaml
from pydantic import Field

from multiagentfailbench.canonical import canonical_json, content_hash, derive_seed, file_sha256
from multiagentfailbench.config import (
    MOCK_MODEL_CONFIG,
    ResolvedExperiment,
    load_experiment,
    load_model_config,
    load_subset_ids,
)
from multiagentfailbench.evaluators import ReferenceStore
from multiagentfailbench.evaluators.answer_keys import answer_key_for
from multiagentfailbench.evaluators.fault_validation import validate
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
from multiagentfailbench.injection.operators import (
    FAULT_TYPE,
    LOCATION_EDGE,
    LocationId,
    Mutation,
    UnitChange,
    propose,
)
from multiagentfailbench.orchestration.chain import ChainWorkflow, RunContext
from multiagentfailbench.schemas.common import FrozenModel
from multiagentfailbench.schemas.fault import InjectionResult
from multiagentfailbench.schemas.message import CandidateContent, PlanContent
from multiagentfailbench.tracing.reader import Trace, TraceIntegrityError, read_trace
from multiagentfailbench.tracing.writer import TraceRecorder

PROTOCOL_VERSION = "p4-fault-protocol-v1"
BranchKind = Literal["identity", "P0", "F1", "F2"]
CALLS_PER_LOCATION = {"L1": 2, "L2": 1}


class SourceSpec(FrozenModel):
    config: Path
    config_hash: str
    condition: str
    repetition: int = 0


class SubsetSpec(FrozenModel):
    subset_manifest: Path
    subset: str


class GridSpec(FrozenModel):
    operators: tuple[Literal["F1", "F2"], ...] = ("F1", "F2")
    locations: tuple[LocationId, ...] = ("L1", "L2")
    severities: tuple[Literal["S1", "S2"], ...] = ("S1", "S2")
    controls: tuple[Literal["identity", "P0"], ...] = ("identity", "P0")


class InjectionConfig(FrozenModel):
    name: str
    protocol_version: Literal["p4-fault-protocol-v1"]
    source: SourceSpec
    tasks: SubsetSpec
    grid: GridSpec = GridSpec()
    max_candidates: int = Field(default=25, ge=1)
    base_seed: int
    output_root: Path = Path("results/raw")
    calls_per_s_estimate: float = Field(default=2.45, gt=0)  # measured E0 throughput (G07)


class Branch(FrozenModel):
    branch_id: str
    source_run_id: str
    task_id: str
    domain: str
    location: LocationId
    edge: tuple[str, str]
    kind: BranchKind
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
    # E0 facts about the source run (clean, fixed before any branch runs)
    source_candidate_correct: bool | None
    source_final_correct: bool | None
    source_verifier_decision: str | None


class InjectionManifest(FrozenModel):
    name: str
    protocol_version: str
    config_hash: str
    source_config_hash: str
    source_namespace: str
    backend: str
    tasks_sha256: str
    references_sha256: str
    source_trace_sha256: dict[str, str]
    branches: tuple[Branch, ...]


class ResolvedInjection(FrozenModel):
    config: InjectionConfig
    config_hash: str
    backend: str

    @property
    def namespace_dir(self) -> Path:
        return self.config.output_root / self.config.name / self.config_hash.split(":")[1][:12]


def load_injection(path: Path, backend_override: Literal["mock"] | None = None):
    cfg = InjectionConfig.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))
    src = load_experiment(cfg.source.config)  # the real source namespace, never the mock one
    if src.config_hash != cfg.source.config_hash:
        raise ExperimentError(
            f"source config hash {src.config_hash} != pinned {cfg.source.config_hash}; "
            "the source experiment changed"
        )
    if cfg.source.condition not in src.workflows or not isinstance(
        src.workflows[cfg.source.condition], ChainWorkflow
    ):
        raise ExperimentError(f"{cfg.source.condition!r} is not a chain condition of the source")
    model = load_model_config(MOCK_MODEL_CONFIG) if backend_override == "mock" else src.model
    backend = model.backend
    resolved = {
        "injection": cfg.model_dump(mode="json"),
        "source_resolved": src.resolved,
        "execution_model": model.model_dump(mode="json"),
        "backend_override": backend_override,
    }
    inj = ResolvedInjection(config=cfg, config_hash=content_hash(resolved), backend=backend)
    return inj, src, model


# --------------------------------------------------------------------------- planning
def _branch_id(source_run_id: str, loc: str, kind: str, sev: str) -> str:
    from multiagentfailbench.canonical import sha256_hex

    return "inj_" + sha256_hex(f"{source_run_id}|{loc}|{kind}|{sev}|{PROTOCOL_VERSION}")[:16]


def _sources(src: ResolvedExperiment, inj: ResolvedInjection) -> list:
    keep = load_subset_ids(inj.config.tasks.subset_manifest, inj.config.tasks.subset)
    runs = [
        r
        for r in effective_results(src.namespace_dir)
        if r.condition_id == inj.config.source.condition
        and r.repetition == inj.config.source.repetition
        and r.task_id in keep
    ]
    if len({r.task_id for r in runs}) != len(keep):
        raise ExperimentError("not every subset task has a completed source run")
    return sorted(runs, key=lambda r: r.task_id)


def plan_injection(inj: ResolvedInjection, src: ResolvedExperiment) -> InjectionManifest:
    store = ReferenceStore.load(src.config.tasks.references_path)
    sources = _sources(src, inj)
    branches: list[Branch] = []
    trace_sha: dict[str, str] = {}
    run_seeds = {p["run_id"]: p["run_seed"] for p in _planned(src)}
    for r in sources:
        tpath = src.namespace_dir / "traces" / f"{r.run_id}.jsonl"
        trace_sha[r.run_id] = file_sha256(tpath)
        trace = read_trace(tpath)
        task = src.task(r.task_id)
        msgs = trace.messages()
        common = {
            "source_run_id": r.run_id,
            "task_id": r.task_id,
            "domain": task.domain,
            "run_seed": run_seeds[r.run_id],
            "source_candidate_correct": _candidate_success(r),
            "source_final_correct": _success(r),
            "source_verifier_decision": r.verifier_decision,
        }
        for loc in inj.config.grid.locations:
            edge = LOCATION_EDGE[loc]
            target = next((m for m in msgs if (m.sender, m.receiver) == edge), None)
            if target is None:
                raise ExperimentError(f"{r.run_id}: edge {edge} never reached")
            specs: list[tuple[BranchKind, str]] = [(c, "S0") for c in inj.config.grid.controls]
            specs += [
                (op, s) for op in inj.config.grid.operators for s in inj.config.grid.severities
            ]
            for kind, sev in specs:
                bid = _branch_id(r.run_id, loc, kind, sev)
                base = {
                    **common,
                    "branch_id": bid,
                    "location": loc,
                    "edge": edge,
                    "kind": kind,
                    "severity": sev,
                    "at_message_id": target.message_id,
                }
                if kind == "identity":
                    branches.append(
                        Branch(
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
                seed = derive_seed(inj.config.base_seed, r.run_id, kind, loc, sev)
                prop = propose(kind, loc, sev, target.content, task, seed)  # type: ignore[arg-type]
                chosen: Mutation | None = None
                invalid: list[str] = []
                evidence: dict = {}
                examined = 0
                for cand in prop.candidates[: inj.config.max_candidates]:
                    examined += 1
                    # structural validity: the schema re-validates; derive() re-hashes
                    try:
                        type(target.content).model_validate(cand.content.model_dump())
                    except ValueError as e:
                        invalid.append(f"structural: {e}"[:200])
                        continue
                    ok, why, ev = validate(task, store, cand, target.content)
                    if ok:
                        chosen, evidence = cand, ev
                        break
                    invalid.append(why)
                if chosen is None:
                    reason = prop.not_applicable or "no_semantically_valid_target"
                    branches.append(
                        Branch(
                            **base,
                            fault_type=FAULT_TYPE[kind],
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
                    Branch(
                        **base,
                        fault_type=FAULT_TYPE[kind],
                        mutation_seed=seed,
                        status="executable",
                        reason="valid",
                        target_field=chosen.target_field,
                        changes=chosen.changes,
                        delivered_content=chosen.content.model_dump(mode="json"),
                        candidates_examined=examined,
                        invalid_candidates=tuple(invalid),
                        validation_evidence=evidence,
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
    return InjectionManifest(
        name=inj.config.name,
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


def _planned(src: ResolvedExperiment) -> list:
    return json.loads((src.namespace_dir / "run_manifest.json").read_text())["planned"]


def _content(b: Branch) -> PlanContent | CandidateContent:
    assert b.delivered_content is not None
    if b.location == "L1":
        return PlanContent.model_validate(b.delivered_content)
    return CandidateContent.model_validate(b.delivered_content)


# --------------------------------------------------------------------------- dry run
def _source_calls(trace: Trace, roles: set[str]) -> list[dict]:
    out = []
    for e in trace.events:
        if e.event_type == "model_response" and e.agent_role in roles:
            out.append(
                {
                    "role": e.agent_role,
                    "in": e.payload["usage"]["input_tokens"],
                    "out": e.payload["usage"]["output_tokens"],
                }
            )
    return out


def dry_run(inj: ResolvedInjection, src: ResolvedExperiment, manifest: InjectionManifest) -> dict:
    """Branch counts, call/token/runtime estimates and context-length feasibility."""
    ex = [b for b in manifest.branches if b.status == "executable"]
    limit = src.model.serving.get("max_model_len")
    max_out = src.config.sampling.max_tokens
    est_in = est_out = 0
    worst_prompt = 0
    traces: dict[str, Trace] = {}
    for b in ex:
        tr = traces.setdefault(
            b.source_run_id, read_trace(src.namespace_dir / "traces" / f"{b.source_run_id}.jsonl")
        )
        roles = {"executor", "verifier"} if b.location == "L1" else {"verifier"}
        calls = _source_calls(tr, roles)
        delta = 0
        if b.delivered_content is not None:
            orig = next(m for m in tr.messages() if m.message_id == b.at_message_id)
            delta = len(canonical_json(b.delivered_content)) - len(
                canonical_json(orig.content.model_dump(mode="json"))
            )
        delta_tok = max(0, delta // 3 + 1)  # conservative chars-per-token for growth
        for c in calls:
            est_in += c["in"] + (delta_tok if c["role"] == roles_first(b.location) else 0)
            est_out += c["out"]
            worst_prompt = max(worst_prompt, c["in"] + delta_tok)
    calls = sum(CALLS_PER_LOCATION[b.location] for b in ex)
    by = lambda key: _count(manifest.branches, key)  # noqa: E731
    return {
        "namespace": str(inj.namespace_dir),
        "config_hash": inj.config_hash,
        "backend": inj.backend,
        "sources": len(manifest.source_trace_sha256),
        "planned_branches": len(manifest.branches),
        "executable_branches": len(ex),
        "executable_injected": sum(1 for b in ex if b.kind in ("F1", "F2")),
        "by_status": by(lambda b: b.status),
        "by_kind_location_status": by(lambda b: f"{b.kind}/{b.location}/{b.severity}/{b.status}"),
        "by_domain_executable": by(
            lambda b: f"{b.domain}/{b.kind}" if b.status == "executable" else None
        ),
        "invalid_candidates_total": sum(len(b.invalid_candidates) for b in manifest.branches),
        "expected_model_calls": calls,
        "expected_input_tokens": est_in,
        "expected_output_tokens": est_out,
        "estimated_runtime_s": round(calls / inj.config.calls_per_s_estimate, 1),
        "context": {
            "max_model_len": limit,
            "max_tokens": max_out,
            "worst_prompt_tokens_estimate": worst_prompt,
            "feasible": limit is None or worst_prompt + (max_out or 0) <= limit,
        },
    }


def roles_first(loc: str) -> str:
    return "executor" if loc == "L1" else "verifier"


def _count(items, key) -> dict:
    out: dict[str, int] = {}
    for b in items:
        k = key(b)
        if k is not None:
            out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items()))


# --------------------------------------------------------------------------- execution
async def run_injection(
    inj: ResolvedInjection,
    src: ResolvedExperiment,
    model,
    *,
    limit: int | None = None,
    dry: bool = False,
    client_factory=build_client,
) -> dict:
    if src.config.draft and model.backend != "mock":
        raise ExperimentError("source config is a draft; real backends are refused (D-029)")
    require_execution_approval(
        name=src.config.name,
        config_hash=src.config_hash,
        required=src.config.requires_execution_approval,
        backend=model.backend,
    )
    ns = inj.namespace_dir
    with namespace_lock(ns):
        manifest = plan_injection(inj, src)
        write_or_verify_json(ns / "injection_manifest.json", manifest)
        if dry:
            report = dry_run(inj, src, manifest)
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
        status_lock = asyncio.Lock()
        sem = asyncio.Semaphore(src.config.max_concurrency)
        shim = SimpleNamespace(config_hash=inj.config_hash)

        async def one(b: Branch) -> None:
            async with sem:
                task = src.task(b.task_id)
                source = read_trace(src.namespace_dir / "traces" / f"{b.source_run_id}.jsonl")
                recorder = TraceRecorder(b.branch_id, task.task_id, inj.config_hash)
                ctx = RunContext(
                    run_id=b.branch_id,
                    task=task,
                    condition_id=inj.config.source.condition,
                    repetition=inj.config.source.repetition,
                    config_hash=inj.config_hash,
                    client=client,
                    sampling=src.config.sampling.model_copy(update={"seed": b.run_seed}),
                    limits=src.config.limits,
                    recorder=recorder,
                    answer_key=answer_key_for(task.evaluator_type),
                    output_policy=src.config.output_policy,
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
                    repetition=inj.config.source.repetition,
                    replay_of=b.source_run_id,
                )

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
    executable = sum(1 for b in manifest.branches if b.status == "executable")
    return {
        "namespace": str(ns),
        "planned_branches": len(manifest.branches),
        "executable": executable,
        "already_completed": len(done),
        "executed": len(pending),
        "remaining": executable - len(done) - len(pending),
    }


# --------------------------------------------------------------------------- audit
FORBIDDEN_IN_CONTEXT = (
    "information_loss",
    "factual_corruption",
    "placebo",
    "fault_injected",
    "semantically_valid",
    "message_transform",
    "inj_",
)


def _strings(x) -> list[str]:
    if isinstance(x, str):
        return [x]
    if isinstance(x, dict):
        return [s for v in x.values() for s in _strings(v)]
    if isinstance(x, (list, tuple)):
        return [s for v in x for s in _strings(v)]
    return []


def _reference_canaries(src: ResolvedExperiment, min_len: int = 20) -> dict[str, list[str]]:
    """Long reference strings not contained in the task input; must never reach any agent."""
    store = ReferenceStore.load(src.config.tasks.references_path)
    out: dict[str, list[str]] = {}
    for t in src.tasks:
        ref = store.get(t.reference_id).model_dump(exclude={"reference_id", "schema_version"})
        out[t.task_id] = sorted(
            {
                s.strip()
                for s in _strings(ref)
                if len(s.strip()) >= min_len and s.strip() not in t.input
            }
        )
    return out


def audit_injection(inj: ResolvedInjection, src: ResolvedExperiment) -> dict:
    ns = inj.namespace_dir
    errors: list[str] = []
    mpath = ns / "injection_manifest.json"
    if not mpath.exists():
        return {"ok": False, "errors": ["no injection_manifest.json"]}
    m = InjectionManifest.model_validate(json.loads(mpath.read_text(encoding="utf-8")))
    # determinism: re-planning reproduces the manifest byte for byte
    replanned = canonical_json(plan_injection(inj, src))
    deterministic = replanned == mpath.read_text(encoding="utf-8")
    if not deterministic:
        errors.append("re-planning does not reproduce the manifest")
    # immutability of inputs
    if file_sha256(src.config.tasks.tasks_path) != m.tasks_sha256:
        errors.append("tasks file changed")
    if file_sha256(src.config.tasks.references_path) != m.references_sha256:
        errors.append("references file changed")
    for rid, sha in m.source_trace_sha256.items():
        if file_sha256(src.namespace_dir / "traces" / f"{rid}.jsonl") != sha:
            errors.append(f"source trace {rid} changed")
    # protocol exclusions never executed
    from multiagentfailbench.injection.operators import EXCLUDED

    for b in m.branches:
        if (b.domain, b.kind, b.location) in EXCLUDED and b.status == "executable":
            errors.append(f"{b.branch_id}: excluded cell executed")
    ex = {b.branch_id: b for b in m.branches if b.status == "executable"}
    tdir = ns / "traces"
    traces = {p.stem: p for p in tdir.glob("*.jsonl")} if tdir.exists() else {}
    for rid in traces:
        if rid not in ex:
            errors.append(f"trace {rid} not an executable branch")
    status = load_status(ns) if (ns / "run_status.jsonl").exists() else []
    ids = [r.run_id for r in status]
    if len(ids) != len(set(ids)):
        errors.append("duplicate run_status entries")
    if set(ids) != set(traces):
        errors.append("run_status/trace mismatch")
    for r in status:
        if r.run_id in traces and r.trace_sha256 != file_sha256(traces[r.run_id]):
            errors.append(f"{r.run_id}: trace checksum differs from run_status")
    counts = {
        "contexts": 0,
        "delivered_seen_by_receiver": 0,
        "label_hits": 0,
        "reference_canary_hits": 0,
        "lineage_ok": 0,
    }
    canaries = _reference_canaries(src)
    for bid, path in traces.items():
        b = ex[bid]
        try:
            tr = read_trace(path)
        except TraceIntegrityError as e:
            errors.append(f"{bid}: {e}")
            continue
        src_msgs = {
            x.message_id: x
            for x in read_trace(
                src.namespace_dir / "traces" / f"{b.source_run_id}.jsonl"
            ).messages()
        }
        start = tr.events[0].payload
        ok = start.get("replay_of") == b.source_run_id and start.get("replay_at_message_id") == (
            b.at_message_id
        )
        original = src_msgs[b.at_message_id]
        if original.content_hash != b.injection.original_hash:
            errors.append(f"{bid}: original message hash differs from manifest")
            ok = False
        delivered = None
        for e in tr.of_type("message_created"):
            msg = e.payload["message"]
            if e.payload.get("replayed"):
                s = src_msgs.get(msg["message_id"])
                if s is None or s.content_hash != msg["content_hash"]:
                    errors.append(
                        f"{bid}: replayed message {msg['message_id']} differs from source"
                    )
                    ok = False
                if msg["message_id"] == b.at_message_id:
                    delivered = msg
            elif delivered is None and msg["message_id"].endswith("x"):
                delivered = msg
        injected = tr.of_type("fault_injected")
        if b.kind == "identity":
            if injected or delivered is None or delivered["content_hash"] != original.content_hash:
                errors.append(f"{bid}: identity branch did not deliver the original message")
                ok = False
        else:
            if (
                len(injected) != 1
                or delivered is None
                or delivered["content_hash"] != b.injection.mutated_hash
                or tuple(delivered["parent_message_ids"]) != (b.at_message_id,)
            ):
                errors.append(f"{bid}: delivered message does not match manifest / lineage")
                ok = False
        counts["lineage_ok"] += ok
        # label isolation + delivery to the receiver
        receiver = b.edge[1]
        view = (
            canonical_json(_content(b).model_dump(mode="json", exclude={"kind"}))
            if b.delivered_content is not None
            else canonical_json(original.content.model_dump(mode="json", exclude={"kind"}))
        )
        for e in tr.of_type("agent_invocation"):
            counts["contexts"] += 1
            text = "\n".join(c["content"] for c in e.payload["context"])
            hits = [s for s in FORBIDDEN_IN_CONTEXT if s in text]
            hits += [x for x in (bid, str(b.mutation_seed)) if b.mutation_seed and x in text]
            if hits:
                counts["label_hits"] += len(hits)
                errors.append(f"{bid}: fault label in agent context: {hits}")
            leaked = [c[:40] for c in canaries.get(b.task_id, ()) if c in text]
            if leaked:
                counts["reference_canary_hits"] += len(leaked)
                errors.append(f"{bid}: reference text in agent context: {leaked}")
            if e.agent_role == receiver and view in text:
                counts["delivered_seen_by_receiver"] += 1
    return {
        "ok": not errors,
        "deterministic_replan": deterministic,
        "executable": len(ex),
        "traces": len(traces),
        "status_rows": len(status),
        **counts,
        "errors": errors[:50],
    }
