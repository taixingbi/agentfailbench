"""Experiment execution with resume and duplicate-run prevention.

Namespace layout (results/raw/<experiment>/<config_hash[:12]>/):
    run_manifest.json   planned runs in execution order (immutable once written)
    config.json         resolved config that was hashed
    environment.jsonl   one environment snapshot per execution session
    traces/<run_id>.jsonl   atomically committed per-run trace (existence = completed)
    run_status.jsonl    append-only RunResult per completed run
    evaluations.jsonl   append-only ReEvaluation records for runs whose scoring hit an
                        evaluator infrastructure error (see `reevaluate`)
    replays/<set>/      identity-replay sets (see experiments/replay.py)
    .lock               exclusive lock held while a session is running
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from multiagentfailbench.canonical import canonical_json, file_sha256
from multiagentfailbench.config import ModelConfig, ResolvedExperiment
from multiagentfailbench.evaluators import ReferenceStore, evaluate
from multiagentfailbench.evaluators.answer_keys import answer_key_for
from multiagentfailbench.evaluators.sandbox import SandboxUnavailable
from multiagentfailbench.experiments.environment import capture_environment
from multiagentfailbench.experiments.manifest import PlannedRun, RunManifest, plan_runs
from multiagentfailbench.models.client import ModelClient
from multiagentfailbench.models.mock_client import MockClient
from multiagentfailbench.models.openai_compat import OpenAICompatClient
from multiagentfailbench.orchestration.chain import RunContext, WorkflowOutcome
from multiagentfailbench.schemas.result import EvaluationResult, ReEvaluation, RunResult
from multiagentfailbench.schemas.task import Task
from multiagentfailbench.tracing.reader import read_trace
from multiagentfailbench.tracing.writer import TraceRecorder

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


APPROVAL_DIR = Path("approvals/execution")


def approval_path(name: str, config_hash: str, root: Path = APPROVAL_DIR) -> Path:
    return root / f"{name}_{config_hash.split(':')[-1][:12]}.json"


def execution_approval_status(
    name: str, config_hash: str, root: Path = APPROVAL_DIR
) -> tuple[bool, str]:
    """(approved, reason). A valid record names this exact config and its full hash."""
    p = approval_path(name, config_hash, root)
    if not p.is_file():
        return False, f"no approval record at {p}"
    try:
        rec = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return False, f"unreadable approval record {p}: {e}"
    missing = [
        k
        for k in ("config_name", "config_hash", "approved_by", "approved_at", "authorization")
        if not rec.get(k)
    ]
    if missing:
        return False, f"approval record {p} lacks {missing}"
    if rec["config_name"] != name or rec["config_hash"] != config_hash:
        return False, f"approval record {p} is for {rec['config_name']} {rec['config_hash']}"
    return True, f"approved by {rec['approved_by']} at {rec['approved_at']}"


def require_execution_approval(
    *, name: str, config_hash: str, required: bool, backend: str, root: Path = APPROVAL_DIR
) -> None:
    """Frozen configs (D-049) need an explicit, hash-bound approval record for real backends.

    This gate is separate from `draft` (D-029): a frozen, non-draft config is still refused until
    an approval record for its exact hash exists. Mock and dry runs are never gated.
    """
    if not required or backend == "mock":
        return
    ok, reason = execution_approval_status(name, config_hash, root)
    if not ok:
        raise ExperimentError(
            f"{name}: frozen config requires a separate execution approval (D-049); {reason}. "
            "Freezing a config does not authorize real-model execution."
        )


def ensure_execution_authorized(exp: ResolvedExperiment) -> None:
    """A draft config may only run on the mock backend (D-029). Dry runs never reach here.

    A config with `requires_execution_approval` additionally needs an approval record (D-049).
    """
    if exp.config.draft and exp.model.backend != "mock":
        raise ExperimentError(
            f"{exp.config.name}: draft config is not authorized for real-model execution; "
            "use --dry-run or --backend mock"
        )
    require_execution_approval(
        name=exp.config.name,
        config_hash=exp.config_hash,
        required=exp.config.requires_execution_approval,
        backend=exp.model.backend,
    )


async def run_experiment(
    exp: ResolvedExperiment,
    *,
    client_factory: ClientFactory = build_client,
    limit: int | None = None,
) -> SessionSummary:
    ns = exp.namespace_dir
    ensure_execution_authorized(exp)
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
        scorer = Scorer(store, asyncio.Semaphore(exp.config.sandbox_concurrency))
        status_lock = asyncio.Lock()
        sem = asyncio.Semaphore(exp.config.max_concurrency)
        try:
            # TaskGroup cancels sibling runs when one crashes. Uncommitted runs leave no trace,
            # so a later resume re-executes exactly those.
            async with asyncio.TaskGroup() as tg:
                for p in pending:
                    tg.create_task(_execute_one(exp, p, client, scorer, sem, status_lock))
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


class Scorer:
    """Runs evaluators off the event loop, capping concurrent sandbox containers.

    An evaluator *infrastructure* failure (SandboxUnavailable) is returned as an error string,
    never as a score. Any other exception propagates and aborts the session (D-021).
    """

    def __init__(self, store: ReferenceStore, sandbox_sem: asyncio.Semaphore) -> None:
        self.store = store
        self.sandbox_sem = sandbox_sem

    async def score(
        self, task: Task, answer: str | None
    ) -> tuple[EvaluationResult | None, str | None]:
        try:
            if task.evaluator_type == "humaneval_exec":
                async with self.sandbox_sem:
                    return await asyncio.to_thread(evaluate, task, answer, self.store), None
            return await asyncio.to_thread(evaluate, task, answer, self.store), None
        except SandboxUnavailable as e:
            return None, f"SandboxUnavailable: {e}"[:1000]

    async def score_outcome(
        self, task: Task, final_answer: str | None, candidate_answer: str | None
    ) -> tuple[EvaluationResult | None, EvaluationResult | None, str | None]:
        """Score the final answer and, if it differs, the last candidate (for false rejection)."""
        evaluation, err = await self.score(task, final_answer)
        cand_eval, cand_err = None, None
        if candidate_answer is not None and candidate_answer != final_answer:
            cand_eval, cand_err = await self.score(task, candidate_answer)
        errors = [f"{k}: {e}" for k, e in (("final", err), ("candidate", cand_err)) if e]
        return evaluation, cand_eval, "; ".join(errors) or None


async def finish_run(
    exp: ResolvedExperiment,
    scorer: Scorer,
    task: Task,
    outcome: WorkflowOutcome,
    recorder: TraceRecorder,
    trace_path: Path,
    status_path: Path,
    status_lock: asyncio.Lock,
    *,
    condition_id: str,
    repetition: int,
    replay_of: str | None = None,
) -> RunResult:
    """Evaluate independently after termination, commit the trace, append the run status."""
    evaluation, cand_eval, error = await scorer.score_outcome(
        task, outcome.final_answer, outcome.candidate_answer
    )
    recorder.emit(
        "evaluation",
        {
            "evaluation": evaluation,
            "candidate_evaluation": cand_eval,
            "evaluation_error": error,
        },
        agent_role=None,
    )
    result = RunResult(
        run_id=recorder.run_id,
        task_id=task.task_id,
        condition_id=condition_id,
        repetition=repetition,
        config_hash=exp.config_hash,
        termination_reason=outcome.termination_reason,
        termination_detail=outcome.termination_detail,
        final_answer=outcome.final_answer,
        agent_calls=outcome.agent_calls,
        usage=outcome.usage,
        latency_ms=outcome.latency_ms,
        evaluation=evaluation,
        evaluation_error=error,
        verifier_decision=outcome.verifier_decision,
        candidate_answer=outcome.candidate_answer,
        candidate_evaluation=cand_eval,
        replay_of=replay_of,
    )
    recorder.commit(trace_path)
    committed = read_trace(trace_path)  # fail fast if what was written is not valid
    result = result.model_copy(
        update={"trace_sha256": file_sha256(trace_path), "trace_head_hash": committed.head_hash}
    )
    async with status_lock:
        with open(status_path, "a", encoding="utf-8") as f:
            f.write(canonical_json(result) + "\n")
    return result


async def _execute_one(
    exp: ResolvedExperiment,
    planned: PlannedRun,
    client: ModelClient,
    scorer: Scorer,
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
            answer_key=answer_key_for(task.evaluator_type),
            output_policy=exp.config.output_policy,
        )
        outcome = await workflow.run(ctx)
        await finish_run(
            exp,
            scorer,
            task,
            outcome,
            recorder,
            exp.namespace_dir / "traces" / f"{planned.run_id}.jsonl",
            exp.namespace_dir / "run_status.jsonl",
            status_lock,
            condition_id=planned.condition_id,
            repetition=planned.repetition,
        )


def load_status(ns_dir: Path) -> list[RunResult]:
    path = ns_dir / "run_status.jsonl"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return [RunResult.model_validate(json.loads(line)) for line in f if line.strip()]


def load_reevaluations(status_dir: Path) -> dict[str, ReEvaluation]:
    """Latest re-evaluation per run_id (append-only file; later lines win)."""
    path = status_dir / "evaluations.jsonl"
    out: dict[str, ReEvaluation] = {}
    if path.exists():
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    r = ReEvaluation.model_validate(json.loads(line))
                    out[r.run_id] = r
    return out


def effective_results(status_dir: Path) -> list[RunResult]:
    """run_status with re-evaluations applied to runs that had an evaluation infra error.

    A re-evaluation never overrides a run that was scored at commit time.
    """
    re = load_reevaluations(status_dir)
    out = []
    for r in load_status(status_dir):
        if r.evaluation_error and r.run_id in re:
            e = re[r.run_id]
            r = r.model_copy(
                update={
                    # Fill only what was missing; a commit-time score is kept as recorded.
                    "evaluation": r.evaluation or e.evaluation,
                    "candidate_evaluation": r.candidate_evaluation or e.candidate_evaluation,
                    "evaluation_error": None,
                }
            )
        out.append(r)
    return out


def status_dirs(exp: ResolvedExperiment) -> list[Path]:
    """The main namespace plus every replay set under it."""
    ns = exp.namespace_dir
    replays = sorted(p for p in (ns / "replays").glob("*") if p.is_dir()) if ns.exists() else []
    return [ns, *replays]


async def reevaluate(exp: ResolvedExperiment) -> dict:
    """Score runs left unscored by an evaluator infrastructure error. Traces are not touched."""
    ns = exp.namespace_dir
    store = ReferenceStore.load(exp.config.tasks.references_path)
    scorer = Scorer(store, asyncio.Semaphore(exp.config.sandbox_concurrency))
    summary = {"rescored": 0, "still_failing": 0, "dirs": {}}
    with namespace_lock(ns):
        for d in status_dirs(exp):
            pending = [r for r in effective_results(d) if r.evaluation_error]
            done = fail = 0
            for r in pending:
                task = exp.task(r.task_id)
                ev, cev, err = await scorer.score_outcome(task, r.final_answer, r.candidate_answer)
                if err or ev is None:
                    fail += 1
                    continue
                rec = ReEvaluation(
                    run_id=r.run_id,
                    evaluation=ev,
                    candidate_evaluation=cev,
                    timestamp_ns=time.time_ns(),
                )
                with open(d / "evaluations.jsonl", "a", encoding="utf-8") as f:
                    f.write(canonical_json(rec) + "\n")
                done += 1
            summary["dirs"][str(d)] = {"pending": len(pending), "rescored": done, "failed": fail}
            summary["rescored"] += done
            summary["still_failing"] += fail
    return summary
