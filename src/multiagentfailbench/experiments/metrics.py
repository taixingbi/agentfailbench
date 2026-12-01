"""E0 metrics (p3_design §2), computed only from recorded run statuses. Definitions are frozen
here, before any real-model run (D-022).

Outputs (written into the namespace; derived, always regenerable):
    evaluation_results.parquet   one row per run (main + replay sets)
    metrics.json                 aggregates below, with input checksums

Definitions:
  - scored run: has an evaluation. Runs with an evaluator infrastructure error and no
    re-evaluation are *unscored*: excluded from every rate's denominator, counted separately.
  - TSR = successes / scored runs. A run without a final answer (rejected, invalid output,
    timeout, ...) is scored as a failure.
  - 95% CI: task-clustered percentile bootstrap. Tasks are resampled with replacement (all runs
    of a resampled task move together); B = 2000; RNG seeded with the experiment seed.
  - completion rate = completed / runs; invalid-output rate = invalid_output / runs.
  - verifier false acceptance = accept AND final answer incorrect, over scored accepts.
  - verifier false rejection = reject AND the rejected candidate is correct, over rejects whose
    candidate was scored.
  - usage is reported per usage source and never summed across sources.
  - latency percentiles use the nearest-rank method over runs.
  - variability: per task, over its scored runs: always / never / sometimes correct.
  - clean-qualified subset: tasks of the qualifying condition with every repetition scored and
    success fraction >= threshold (default 2/3). Used only for conditional recovery analysis.
  - replay agreement (noise floor): per (replay, source) pair with both scored, the share with
    equal success, success flips in each direction, and identical final answers.
"""

from __future__ import annotations

import json
import math
import random
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from multiagentfailbench.canonical import file_sha256
from multiagentfailbench.config import ResolvedExperiment, load_subset_ids
from multiagentfailbench.experiments.runner import effective_results, status_dirs
from multiagentfailbench.schemas.result import RunResult

METRICS_VERSION = "1.0.0"
BOOTSTRAP_B = 2000


def _success(r: RunResult) -> bool | None:
    return r.evaluation.success if r.evaluation is not None else None


def _candidate_success(r: RunResult) -> bool | None:
    if r.candidate_evaluation is not None:
        return r.candidate_evaluation.success
    if r.candidate_answer is not None and r.candidate_answer == r.final_answer:
        return _success(r)
    return None


def _nearest_rank(values: list[float], q: float) -> float | None:
    if not values:
        return None
    v = sorted(values)
    return v[max(0, math.ceil(q * len(v)) - 1)]


def cluster_bootstrap_ci(
    per_task: dict[str, list[bool]], seed: int, b: int = BOOTSTRAP_B
) -> tuple[float, float] | None:
    tasks = sorted(t for t, xs in per_task.items() if xs)
    if not tasks:
        return None
    rng = random.Random(seed)
    stats = []
    for _ in range(b):
        s = n = 0
        for t in (tasks[rng.randrange(len(tasks))] for _ in tasks):
            s += sum(per_task[t])
            n += len(per_task[t])
        stats.append(s / n)
    stats.sort()
    return stats[int(0.025 * b)], stats[min(b - 1, int(0.975 * b))]


def _rate(num: int, den: int) -> float | None:
    return num / den if den else None


def _usage(runs: list[RunResult]) -> dict:
    out: dict = {}
    for src in ("server_reported", "estimated"):
        calls = sum(getattr(r.usage, f"{src}_calls") for r in runs)
        inp = sum(getattr(r.usage, f"{src}_input") for r in runs)
        outp = sum(getattr(r.usage, f"{src}_output") for r in runs)
        with_src = [r for r in runs if getattr(r.usage, f"{src}_calls")]
        out[src] = {
            "calls": calls,
            "input_tokens": inp,
            "output_tokens": outp,
            "runs_with_source": len(with_src),
            "mean_input_per_run": _rate(inp, len(with_src)),
            "mean_output_per_run": _rate(outp, len(with_src)),
        }
    out["unavailable_calls"] = sum(r.usage.unavailable_calls for r in runs)
    return out


def _group_metrics(runs: list[RunResult], seed: int) -> dict:
    scored = [r for r in runs if _success(r) is not None]
    per_task: dict[str, list[bool]] = defaultdict(list)
    for r in scored:
        per_task[r.task_id].append(bool(_success(r)))
    successes = sum(1 for r in scored if _success(r))
    terminal = Counter(r.termination_reason for r in runs)
    ci = cluster_bootstrap_ci(per_task, seed)
    var = Counter(
        "always" if all(xs) else "never" if not any(xs) else "sometimes" for xs in per_task.values()
    )
    m: dict = {
        "runs": len(runs),
        "scored": len(scored),
        "unscored_infra": len(runs) - len(scored),
        "tasks": len(per_task),
        "successes": successes,
        "tsr": _rate(successes, len(scored)),
        "tsr_ci95": list(ci) if ci else None,
        "terminal_states": dict(sorted(terminal.items())),
        "completion_rate": _rate(terminal.get("completed", 0), len(runs)),
        "invalid_output_rate": _rate(terminal.get("invalid_output", 0), len(runs)),
        "agent_calls_mean": _rate(sum(r.agent_calls for r in runs), len(runs)),
        "agent_calls_median": _nearest_rank([float(r.agent_calls) for r in runs], 0.5),
        "latency_ms_p50": _nearest_rank([r.latency_ms for r in runs], 0.5),
        "latency_ms_p95": _nearest_rank([r.latency_ms for r in runs], 0.95),
        "usage": _usage(runs),
        "task_variability": {k: var.get(k, 0) for k in ("always", "never", "sometimes")},
    }
    verdicts = [r for r in runs if r.verifier_decision is not None]
    if verdicts:
        dec = Counter(r.verifier_decision for r in verdicts)
        accepts = [
            r for r in verdicts if r.verifier_decision == "accept" and _success(r) is not None
        ]
        rejects = [
            r
            for r in verdicts
            if r.verifier_decision == "reject" and _candidate_success(r) is not None
        ]
        fa = sum(1 for r in accepts if not _success(r))
        fr = sum(1 for r in rejects if _candidate_success(r))
        m["verifier"] = {
            "decisions": dict(sorted(dec.items())),
            "acceptance_rate": _rate(dec.get("accept", 0), len(verdicts)),
            "false_acceptance": {"count": fa, "of_scored_accepts": len(accepts)},
            "false_acceptance_rate": _rate(fa, len(accepts)),
            "false_rejection": {"count": fr, "of_scored_rejects": len(rejects)},
            "false_rejection_rate": _rate(fr, len(rejects)),
        }
    return m


def qualified_subset(
    runs: list[RunResult], condition_id: str, repetitions: int, threshold: Fraction
) -> dict:
    per_task: dict[str, list[bool | None]] = defaultdict(list)
    for r in runs:
        if r.condition_id == condition_id:
            per_task[r.task_id].append(_success(r))
    qualified, not_qualified, undetermined = [], [], []
    for t, xs in sorted(per_task.items()):
        if len(xs) < repetitions or any(x is None for x in xs):
            undetermined.append(t)
        elif Fraction(sum(bool(x) for x in xs), len(xs)) >= threshold:
            qualified.append(t)
        else:
            not_qualified.append(t)
    return {
        "condition_id": condition_id,
        "threshold": f"{threshold.numerator}/{threshold.denominator}",
        "qualified": qualified,
        "not_qualified": not_qualified,
        "undetermined": undetermined,
    }


def replay_agreement(main: list[RunResult], replays: list[RunResult], domain_of: dict) -> dict:
    src = {r.run_id: r for r in main}
    groups: dict[str, list[tuple[RunResult, RunResult]]] = defaultdict(list)
    for r in replays:
        s = src.get(r.replay_of or "")
        if s is None:
            continue
        groups[domain_of[r.task_id]].append((s, r))
        groups["all"].append((s, r))
    out = {}
    for g, pairs in sorted(groups.items()):
        both = [(s, r) for s, r in pairs if _success(s) is not None and _success(r) is not None]
        out[g] = {
            "pairs": len(pairs),
            "scored_pairs": len(both),
            "success_agreement": _rate(sum(_success(s) == _success(r) for s, r in both), len(both)),
            "flips_success_to_failure": sum(1 for s, r in both if _success(s) and not _success(r)),
            "flips_failure_to_success": sum(1 for s, r in both if not _success(s) and _success(r)),
            "identical_final_answer": _rate(
                sum(s.final_answer == r.final_answer for s, r in pairs), len(pairs)
            ),
        }
    return out


def _row(r: RunResult, source: str, domain: str) -> dict:
    detail = r.evaluation.detail if r.evaluation is not None else {}
    return {
        "run_id": r.run_id,
        "source": source,
        "task_id": r.task_id,
        "domain": domain,
        "condition_id": r.condition_id,
        "repetition": r.repetition,
        "replay_of": r.replay_of,
        "termination_reason": r.termination_reason,
        "scored": r.evaluation is not None,
        "success": _success(r),
        "evaluation_error": r.evaluation_error,
        "evaluator": r.evaluation.evaluator if r.evaluation is not None else None,
        "eval_status": str(detail["status"]) if "status" in detail else None,
        "f1": float(detail["f1"]) if "f1" in detail else None,
        "has_final_answer": r.final_answer is not None,
        "verifier_decision": r.verifier_decision,
        "candidate_success": _candidate_success(r),
        "agent_calls": r.agent_calls,
        "latency_ms": r.latency_ms,
        **{f"usage_{k}": v for k, v in r.usage.model_dump().items()},
    }


def compute_metrics(
    exp: ResolvedExperiment,
    *,
    qualify_condition: str | None = None,
    threshold: Fraction = Fraction(2, 3),
    write: bool = True,
    task_subset: tuple[Path, str] | None = None,
) -> dict:
    """Metrics for a namespace. With `task_subset` (manifest, name), only runs on those tasks
    count, and the report is written to metrics_<name>.json (no parquet)."""
    ns = exp.namespace_dir
    domain_of = {t.task_id: t.domain for t in exp.tasks}
    dirs = status_dirs(exp)
    main = effective_results(ns)
    replay_runs = {d.name: effective_results(d) for d in dirs[1:]}
    subset_info = None
    if task_subset is not None:
        keep = load_subset_ids(*task_subset)
        main = [r for r in main if r.task_id in keep]
        replay_runs = {k: [r for r in v if r.task_id in keep] for k, v in replay_runs.items()}
        subset_info = {
            "name": task_subset[1],
            "manifest_sha256": file_sha256(task_subset[0]),
            "n_tasks": len(keep & set(domain_of)),
        }

    groups: dict[tuple[str, str], list[RunResult]] = defaultdict(list)
    for r in main:
        groups[(domain_of[r.task_id], r.condition_id)].append(r)
        groups[("all", r.condition_id)].append(r)
    seed = exp.config.seed
    by_group = {
        f"{dom}/{cond}": _group_metrics(rs, seed) for (dom, cond), rs in sorted(groups.items())
    }

    inputs = {}
    for d in dirs:
        for name in ("run_status.jsonl", "evaluations.jsonl"):
            if (d / name).exists():
                inputs[str((d / name).relative_to(ns))] = file_sha256(d / name)

    report: dict = {
        "metrics_version": METRICS_VERSION,
        "experiment": exp.config.name,
        "config_hash": exp.config_hash,
        "inputs_sha256": inputs,
        "definitions": "see multiagentfailbench/experiments/metrics.py docstring (D-022)",
        "bootstrap": {"B": BOOTSTRAP_B, "seed": seed, "cluster": "task"},
        "task_subset": subset_info,
        "groups": by_group,
    }
    if qualify_condition is not None:
        if qualify_condition not in exp.workflows:
            raise ValueError(f"unknown condition {qualify_condition!r}")
        report["clean_qualified"] = qualified_subset(
            main, qualify_condition, exp.config.repetitions, threshold
        )
    if replay_runs:
        report["replay_agreement"] = {
            name: replay_agreement(main, rs, domain_of) for name, rs in replay_runs.items()
        }

    if write and subset_info is not None:
        (ns / f"metrics_{subset_info['name']}.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )
    elif write:
        rows = [_row(r, "main", domain_of[r.task_id]) for r in main]
        for name, rs in replay_runs.items():
            rows += [_row(r, f"replay:{name}", domain_of[r.task_id]) for r in rs]
        if rows:
            pq.write_table(pa.Table.from_pylist(rows), ns / "evaluation_results.parquet")
        (ns / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
