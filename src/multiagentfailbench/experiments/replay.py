"""Identity replay sets: re-execute downstream agents of completed runs from a stored edge.

This is the clean-vs-clean noise floor that P5 needs (plan §3.9): each replay reuses the source
trace's upstream messages verbatim (same IDs and hashes), delivers the edge message unchanged,
and re-runs only the downstream agents with the *same* run seed, so downstream call seeds match
the source (D-010). Any difference between source and replay is therefore model/serving
nondeterminism, not a design effect. Only the identity transform exists here; fault transforms
are P4.

Layout: <namespace>/replays/<sender>-<receiver>.identity.<condition>/
    replay_manifest.json   planned replays + skipped sources (immutable once written)
    traces/<replay_id>.jsonl, run_status.jsonl, evaluations.jsonl (same contracts as the main
    namespace)
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from multiagentfailbench.canonical import file_sha256, sha256_hex
from multiagentfailbench.config import ResolvedExperiment
from multiagentfailbench.evaluators import ReferenceStore
from multiagentfailbench.evaluators.answer_keys import answer_key_for
from multiagentfailbench.experiments.manifest import RunManifest
from multiagentfailbench.experiments.runner import (
    ClientFactory,
    ExperimentError,
    Scorer,
    build_client,
    completed_run_ids,
    ensure_execution_authorized,
    finish_run,
    load_status,
    namespace_lock,
    write_or_verify_json,
)
from multiagentfailbench.orchestration.chain import ChainWorkflow, RunContext
from multiagentfailbench.schemas.common import FrozenModel, Role
from multiagentfailbench.tracing.reader import TraceIntegrityError, read_trace
from multiagentfailbench.tracing.writer import TraceRecorder

TRANSFORM = "identity"


class PlannedReplay(FrozenModel):
    replay_id: str
    source_run_id: str
    task_id: str
    repetition: int  # source repetition
    replay_index: int
    at_message_id: str
    run_seed: int | None


class SkippedSource(FrozenModel):
    source_run_id: str
    reason: str


class ReplayManifest(FrozenModel):
    experiment: str
    config_hash: str
    condition_id: str
    edge: tuple[Role, Role]
    transform: str
    replays_per_source: int
    planned: tuple[PlannedReplay, ...]
    skipped: tuple[SkippedSource, ...]


def replay_set_dir(exp: ResolvedExperiment, condition_id: str, edge: tuple[Role, Role]) -> Path:
    return exp.namespace_dir / "replays" / f"{edge[0]}-{edge[1]}.{TRANSFORM}.{condition_id}"


def replay_id_for(source_run_id: str, edge: tuple[Role, Role], index: int) -> str:
    return "rpl_" + sha256_hex(f"{source_run_id}|{edge[0]}->{edge[1]}|{TRANSFORM}|{index}")[:16]


def parse_edge(text: str) -> tuple[Role, Role]:
    parts = text.replace("->", "-").split("-")
    if len(parts) != 2 or not all(parts):
        raise ValueError(f"edge must look like 'planner-executor', got {text!r}")
    return parts[0], parts[1]  # type: ignore[return-value]


def plan_replays(
    exp: ResolvedExperiment, condition_id: str, edge: tuple[Role, Role], replays_per_source: int
) -> ReplayManifest:
    if condition_id not in exp.workflows:
        raise ExperimentError(f"unknown condition {condition_id!r}")
    wf = exp.workflows[condition_id]
    if not isinstance(wf, ChainWorkflow):
        raise ExperimentError(f"condition {condition_id!r} is not a chain; nothing to replay")
    roles = wf.roles
    pos = roles.index(edge[1]) if edge[1] in roles else 0
    if pos == 0 or roles[pos - 1] != edge[0]:
        raise ExperimentError(f"edge {edge[0]}->{edge[1]} is not an edge of {roles}")

    ns = exp.namespace_dir
    mpath = ns / "run_manifest.json"
    if not mpath.exists():
        raise ExperimentError(f"no run manifest at {mpath}; run the experiment first")
    manifest = RunManifest.model_validate(json.loads(mpath.read_text(encoding="utf-8")))
    sources = sorted(
        (p for p in manifest.planned if p.condition_id == condition_id), key=lambda p: p.run_id
    )
    done = completed_run_ids(ns)
    missing = [p.run_id for p in sources if p.run_id not in done]
    if missing:
        # A replay set is planned once over the complete source condition, so its manifest is
        # stable and cannot depend on how far the main experiment had progressed.
        raise ExperimentError(
            f"{len(missing)} source run(s) of {condition_id!r} are not completed; finish the "
            "experiment before planning replays"
        )

    planned: list[PlannedReplay] = []
    skipped: list[SkippedSource] = []
    for src in sources:
        trace = read_trace(ns / "traces" / f"{src.run_id}.jsonl")
        edge_msgs = [m for m in trace.messages() if (m.sender, m.receiver) == edge]
        if not edge_msgs:
            skipped.append(SkippedSource(source_run_id=src.run_id, reason="edge never reached"))
            continue
        for i in range(replays_per_source):
            planned.append(
                PlannedReplay(
                    replay_id=replay_id_for(src.run_id, edge, i),
                    source_run_id=src.run_id,
                    task_id=src.task_id,
                    repetition=src.repetition,
                    replay_index=i,
                    at_message_id=edge_msgs[0].message_id,
                    run_seed=src.run_seed,
                )
            )
    return ReplayManifest(
        experiment=exp.config.name,
        config_hash=exp.config_hash,
        condition_id=condition_id,
        edge=edge,
        transform=TRANSFORM,
        replays_per_source=replays_per_source,
        planned=tuple(planned),
        skipped=tuple(skipped),
    )


async def run_replays(
    exp: ResolvedExperiment,
    condition_id: str,
    edge: tuple[Role, Role],
    *,
    replays_per_source: int = 1,
    limit: int | None = None,
    client_factory: ClientFactory = build_client,
) -> dict:
    ensure_execution_authorized(exp)
    set_dir = replay_set_dir(exp, condition_id, edge)
    with namespace_lock(exp.namespace_dir):
        manifest = plan_replays(exp, condition_id, edge, replays_per_source)
        set_dir.mkdir(parents=True, exist_ok=True)
        write_or_verify_json(set_dir / "replay_manifest.json", manifest)
        done = completed_run_ids(set_dir)
        pending = [p for p in manifest.planned if p.replay_id not in done]
        if limit is not None:
            pending = pending[:limit]

        wf = exp.workflows[condition_id]
        assert isinstance(wf, ChainWorkflow)
        store = ReferenceStore.load(exp.config.tasks.references_path)
        scorer = Scorer(store, asyncio.Semaphore(exp.config.sandbox_concurrency))
        client = client_factory(exp.model)
        status_lock = asyncio.Lock()
        sem = asyncio.Semaphore(exp.config.max_concurrency)

        async def one(p: PlannedReplay) -> None:
            async with sem:
                task = exp.task(p.task_id)
                source = read_trace(exp.namespace_dir / "traces" / f"{p.source_run_id}.jsonl")
                recorder = TraceRecorder(p.replay_id, task.task_id, exp.config_hash)
                ctx = RunContext(
                    run_id=p.replay_id,
                    task=task,
                    condition_id=condition_id,
                    repetition=p.repetition,
                    config_hash=exp.config_hash,
                    client=client,
                    sampling=exp.config.sampling.model_copy(update={"seed": p.run_seed}),
                    limits=exp.config.limits,
                    recorder=recorder,
                    answer_key=answer_key_for(task.evaluator_type),
                    output_policy=exp.config.output_policy,
                )
                outcome = await wf.resume_from(ctx, source, p.at_message_id, transform=None)
                await finish_run(
                    exp,
                    scorer,
                    task,
                    outcome,
                    recorder,
                    set_dir / "traces" / f"{p.replay_id}.jsonl",
                    set_dir / "run_status.jsonl",
                    status_lock,
                    condition_id=condition_id,
                    repetition=p.repetition,
                    replay_of=p.source_run_id,
                )

        try:
            async with asyncio.TaskGroup() as tg:
                for p in pending:
                    tg.create_task(one(p))
        except BaseExceptionGroup as eg:
            raise ExperimentError(
                f"replay session aborted: {len(eg.exceptions)} replay(s) crashed; first: "
                f"{eg.exceptions[0]!r}. Completed replays are kept; rerun to resume."
            ) from eg
        finally:
            await client.aclose()

    return {
        "replay_set": str(set_dir),
        "planned": len(manifest.planned),
        "skipped_sources": len(manifest.skipped),
        "already_completed": len(done),
        "executed": len(pending),
        "remaining": len(manifest.planned) - len(done) - len(pending),
    }


def audit_replay_set(exp: ResolvedExperiment, set_dir: Path) -> tuple[dict, list[str]]:
    """Integrity checks for one replay set; errors are prefixed with the set name."""
    name = set_dir.name
    errors: list[str] = []
    mpath = set_dir / "replay_manifest.json"
    if not mpath.exists():
        return {"set": name, "ok": False}, [f"replay {name}: no replay_manifest.json"]
    m = ReplayManifest.model_validate(json.loads(mpath.read_text(encoding="utf-8")))
    if m.config_hash != exp.config_hash:
        errors.append(f"replay {name}: manifest config_hash mismatch")
    planned = {p.replay_id: p for p in m.planned}
    main_done = completed_run_ids(exp.namespace_dir)
    tdir = set_dir / "traces"
    traces = {p.stem: p for p in tdir.glob("*.jsonl")} if tdir.exists() else {}
    for rid, path in traces.items():
        if rid not in planned:
            errors.append(f"replay {name}: trace {rid} not in manifest")
            continue
        try:
            tr = read_trace(path)
        except TraceIntegrityError as e:
            errors.append(f"replay {name}: trace {rid}: {e}")
            continue
        start = tr.events[0].payload
        if start.get("replay_of") != planned[rid].source_run_id:
            errors.append(f"replay {name}: trace {rid} replays the wrong source")
        if planned[rid].source_run_id not in main_done:
            errors.append(f"replay {name}: source {planned[rid].source_run_id} missing")
        if not tr.of_type("evaluation"):
            errors.append(f"replay {name}: trace {rid} has no evaluation event")
    status = load_status(set_dir)
    ids = [r.run_id for r in status]
    if len(ids) != len(set(ids)):
        errors.append(f"replay {name}: duplicate run_status entries")
    if set(ids) != set(traces):
        errors.append(f"replay {name}: run_status/trace mismatch")
    for r in status:
        if r.run_id in traces and r.trace_sha256 != file_sha256(traces[r.run_id]):
            errors.append(f"replay {name}: trace {r.run_id} checksum differs from run_status")
    return {
        "set": name,
        "planned": len(planned),
        "completed": len(traces),
        "skipped_sources": len(m.skipped),
        "ok": not errors,
    }, errors
