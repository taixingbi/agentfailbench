"""Experiment execution with resume and duplicate-run prevention.

Namespace layout (results/raw/<experiment>/<config_hash[:12]>/):
    run_manifest.json   planned runs in execution order (immutable once written)
    config.json         resolved config that was hashed
    environment.jsonl   one environment snapshot per execution session
    traces/<run_id>.jsonl   atomically committed per-run trace (existence = completed)
    run_status.jsonl    append-only RunResult per completed run
    .lock               exclusive lock held while a session is running
"""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from agentfailbench.canonical import canonical_json, file_sha256
from agentfailbench.config import ModelConfig, ResolvedExperiment
from agentfailbench.evaluators import ReferenceStore, evaluate
from agentfailbench.experiments.environment import capture_environment
from agentfailbench.experiments.manifest import PlannedRun, RunManifest, plan_runs
from agentfailbench.models.client import ModelClient
from agentfailbench.models.mock_client import MockClient
from agentfailbench.models.openai_compat import OpenAICompatClient
from agentfailbench.orchestration.chain import RunContext
from agentfailbench.schemas.result import RunResult
from agentfailbench.tracing.reader import read_trace
from agentfailbench.tracing.writer import TraceRecorder

ClientFactory = Callable[[ModelConfig], ModelClient]


class ExperimentError(RuntimeError):
    pass


def build_client(model: ModelConfig) -> ModelClient:
    if model.backend == "mock":
        return MockClient(model.mock)
    assert model.base_url_env is not None
    base_url = os.environ.get(model.base_url_env)
    if not base_url:
        raise ExperimentError(f"environment variable {model.base_url_env} is not set")
    api_key = os.environ.get(model.api_key_env) if model.api_key_env else None
    return OpenAICompatClient(
        base_url=base_url,
        model_id=model.model_id,
        api_key=api_key,
        timeout_s=model.request_timeout_s,
        transport_retries=model.transport_retries,
    )


@contextmanager
def namespace_lock(ns_dir: Path):
    ns_dir.mkdir(parents=True, exist_ok=True)
    lock = ns_dir / ".lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise ExperimentError(
            f"{lock} exists: another session is running, or a previous one crashed. "
            "Verify no process is using this namespace, then remove the lock."
        ) from None
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        lock.unlink(missing_ok=True)


def write_or_verify_json(path: Path, obj: object) -> None:
    text = canonical_json(obj)
    if path.exists():
        if path.read_text(encoding="utf-8") != text:
            raise ExperimentError(
                f"{path} differs from the current plan. A config change needs a new namespace; "
                "never edit an existing one."
            )
        return
    path.write_text(text, encoding="utf-8")


def completed_run_ids(ns_dir: Path) -> set[str]:
    tdir = ns_dir / "traces"
    if not tdir.exists():
        return set()
    return {p.stem for p in tdir.glob("*.jsonl")}


@dataclass
class SessionSummary:
    namespace_dir: Path
    planned: int
    already_completed: int
    executed: int
    remaining: int


async def run_experiment(
    exp: ResolvedExperiment,
    *,
    client_factory: ClientFactory = build_client,
    limit: int | None = None,
) -> SessionSummary:
    ns = exp.namespace_dir
    manifest: RunManifest = plan_runs(exp)
    with namespace_lock(ns):
        write_or_verify_json(ns / "run_manifest.json", manifest)
        write_or_verify_json(ns / "config.json", exp.resolved)
        with open(ns / "environment.jsonl", "a", encoding="utf-8") as f:
            f.write(canonical_json(capture_environment()) + "\n")

        planned_ids = {p.run_id for p in manifest.planned}
        done = completed_run_ids(ns)
        stray = done - planned_ids
        if stray:
            raise ExperimentError(f"traces not in manifest: {sorted(stray)[:5]}")
        pending = [p for p in manifest.planned if p.run_id not in done]
        if limit is not None:
            pending = pending[:limit]

        store = ReferenceStore.load(exp.config.tasks.references_path)
        missing_refs = [t.task_id for t in exp.tasks if t.reference_id not in store]
        if missing_refs:
            raise ExperimentError(f"tasks without references: {missing_refs[:5]}")

        client = client_factory(exp.model)
        status_lock = asyncio.Lock()
        sem = asyncio.Semaphore(exp.config.max_concurrency)
        try:
            # TaskGroup cancels sibling runs when one crashes. Uncommitted runs leave no trace,
            # so a later resume re-executes exactly those.
            async with asyncio.TaskGroup() as tg:
                for p in pending:
                    tg.create_task(_execute_one(exp, p, client, store, sem, status_lock))
        except BaseExceptionGroup as eg:
            raise ExperimentError(
                f"session aborted: {len(eg.exceptions)} run(s) crashed; first: "
                f"{eg.exceptions[0]!r}. Completed runs are kept; rerun to resume."
            ) from eg
        finally:
            await client.aclose()

    return SessionSummary(
        namespace_dir=ns,
        planned=len(manifest.planned),
        already_completed=len(done),
        executed=len(pending),
        remaining=len(manifest.planned) - len(done) - len(pending),
    )


async def _execute_one(
    exp: ResolvedExperiment,
    planned: PlannedRun,
    client: ModelClient,
    store: ReferenceStore,
    sem: asyncio.Semaphore,
    status_lock: asyncio.Lock,
) -> None:
    async with sem:
        task = exp.task(planned.task_id)
        workflow = exp.workflows[planned.condition_id]
        recorder = TraceRecorder(planned.run_id, task.task_id, exp.config_hash)
        sampling = exp.config.sampling.model_copy(update={"seed": planned.run_seed})
        ctx = RunContext(
            run_id=planned.run_id,
            task=task,
            condition_id=planned.condition_id,
            repetition=planned.repetition,
            config_hash=exp.config_hash,
            client=client,
            sampling=sampling,
            limits=exp.config.limits,
            recorder=recorder,
        )
        outcome = await workflow.run(ctx)
        # Independent evaluation happens after termination, outside the workflow. It may run a
        # blocking sandbox, so it goes to a worker thread.
        evaluation = await asyncio.to_thread(evaluate, task, outcome.final_answer, store)
        recorder.emit("evaluation", {"evaluation": evaluation}, agent_role=None)
        result = RunResult(
            run_id=planned.run_id,
            task_id=task.task_id,
            condition_id=planned.condition_id,
            repetition=planned.repetition,
            config_hash=exp.config_hash,
            termination_reason=outcome.termination_reason,
            termination_detail=outcome.termination_detail,
            final_answer=outcome.final_answer,
            agent_calls=outcome.agent_calls,
            usage=outcome.usage,
            latency_ms=outcome.latency_ms,
            evaluation=evaluation,
        )
        trace_path = exp.namespace_dir / "traces" / f"{planned.run_id}.jsonl"
        recorder.commit(trace_path)
        committed = read_trace(trace_path)  # fail fast if what was written is not valid
        result = result.model_copy(
            update={"trace_sha256": file_sha256(trace_path), "trace_head_hash": committed.head_hash}
        )
        async with status_lock:
            with open(exp.namespace_dir / "run_status.jsonl", "a", encoding="utf-8") as f:
                f.write(canonical_json(result) + "\n")


def load_status(ns_dir: Path) -> list[RunResult]:
    path = ns_dir / "run_status.jsonl"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return [RunResult.model_validate(json.loads(line)) for line in f if line.strip()]
