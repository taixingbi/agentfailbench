"""G08-B01 supplementary E0 analysis (reproducible; reads only recorded run statuses and traces).

Complements `experiment metrics` (D-022 definitions, unchanged) with what G08 asks for and the
frozen metrics module does not compute: per-domain tables by subset, paired task-level
differences, verifier transitions and REVISE breakdown, per-agent latency/usage from traces,
budget comparison, and replay answer transitions / cost / lineage.

    uv run python scripts/e0_analysis.py -c configs/experiments/e0_pilot.yaml --out DIR

Definitions (fixed before reading E0 outcomes):
  - Paired difference A-B: per task, mean success over A's scored runs minus mean over B's
    (repetition indices are not matched across conditions, so pairing is at task level). Point
    estimate = mean over tasks with both scored; 95% CI = task-resampling percentile bootstrap
    (B=2000, seed = experiment seed). Also: tasks where A>B, A<B, A=B.
  - Verifier transition (B3, scored candidate and scored final): candidate correctness ->
    final correctness. A rejected run has no final answer and counts as final-incorrect.
  - REVISE: "changed" iff the normalized final answer (whitespace-collapsed) differs from the
    candidate's; correction = candidate incorrect -> final correct; degradation = correct ->
    incorrect.
  - Per-agent latency: per model_response trace event, nearest-rank p50/p95.
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from multiagentfailbench.config import load_experiment, load_subset_ids
from multiagentfailbench.experiments.metrics import (
    _candidate_success,
    _group_metrics,
    _nearest_rank,
    _success,
    replay_agreement,
)
from multiagentfailbench.experiments.runner import effective_results, status_dirs

SPLIT = Path("data/manifests/pilot_prompt_dev_split.json")
PAIRS = [
    ("b1_single_sc3", "b0_single", "B1-B0 repeated independent generation"),
    ("b2_planner_executor", "b0_single", "B2-B0 planning + execution"),
    ("b3_planner_executor_verifier", "b2_planner_executor", "B3-B2 verification"),
    ("b3_planner_executor_verifier", "b1_single_sc3", "B3-B1 specialization at 3 calls"),
]
B3 = "b3_planner_executor_verifier"
B = 2000


def _norm(a: str | None) -> str | None:
    return None if a is None else re.sub(r"\s+", " ", a).strip()


def _pct(xs: list[float]) -> dict:
    return {"n": len(xs), "p50": _nearest_rank(xs, 0.5), "p95": _nearest_rank(xs, 0.95)}


def paired(runs: list, a: str, b: str, seed: int) -> dict:
    per: dict[str, dict[str, list[bool]]] = defaultdict(lambda: defaultdict(list))
    for r in runs:
        s = _success(r)
        if s is not None and r.condition_id in (a, b):
            per[r.task_id][r.condition_id].append(bool(s))
    d = {
        t: sum(v[a]) / len(v[a]) - sum(v[b]) / len(v[b])
        for t, v in sorted(per.items())
        if v[a] and v[b]
    }
    if not d:
        return {"tasks": 0}
    ts = sorted(d)
    rng = random.Random(seed)
    boot = sorted(sum(d[ts[rng.randrange(len(ts))]] for _ in ts) / len(ts) for _ in range(B))
    return {
        "tasks": len(ts),
        "diff": sum(d.values()) / len(ts),
        "ci95": [boot[int(0.025 * B)], boot[min(B - 1, int(0.975 * B))]],
        "tasks_a_better": sum(1 for v in d.values() if v > 0),
        "tasks_b_better": sum(1 for v in d.values() if v < 0),
        "tasks_equal": sum(1 for v in d.values() if v == 0),
    }


def verifier(runs: list) -> dict:
    b3 = [r for r in runs if r.condition_id == B3]
    trans = Counter()
    by_dec: dict[str, Counter] = defaultdict(Counter)
    revise = Counter()
    for r in b3:
        dec = r.verifier_decision
        c, f = _candidate_success(r), _success(r)
        by_dec[str(dec)]["runs"] += 1
        if dec == "revise":
            changed = _norm(r.final_answer) != _norm(r.candidate_answer)
            revise["changed" if changed else "unchanged"] += 1
            if c is not None and f is not None:
                if not c and f:
                    revise["correction"] += 1
                elif c and not f:
                    revise["degradation"] += 1
                elif c and f:
                    revise["correct_kept_correct"] += 1
                else:
                    tag = "changed" if changed else "unchanged"
                    revise[f"incorrect_stayed_incorrect_{tag}"] += 1
            else:
                revise["unscored"] += 1
        if c is None or f is None:
            by_dec[str(dec)]["unscored_candidate_or_final"] += 1
            continue
        k = f"{'correct' if c else 'incorrect'}_to_{'correct' if f else 'incorrect'}"
        trans[k] += 1
        by_dec[str(dec)][k] += 1
    return {
        "b3_runs": len(b3),
        "transitions": {
            k: trans.get(k, 0)
            for k in (
                "correct_to_correct",
                "incorrect_to_correct",
                "correct_to_incorrect",
                "incorrect_to_incorrect",
            )
        },
        "by_decision": {k: dict(v) for k, v in sorted(by_dec.items())},
        "revise": dict(revise),
    }


def trace_calls(ns: Path) -> list[dict]:
    out = []
    for f in sorted((ns / "traces").glob("*.jsonl")):
        cond = None
        for line in f.read_text(encoding="utf-8").splitlines():
            e = json.loads(line)
            if cond is None:
                cond = e.get("payload", {}).get("condition_id")
            if e["event_type"] == "model_response":
                p = e["payload"]
                out.append(
                    {
                        "cond": cond,
                        "role": e["agent_role"],
                        "lat": p["latency_ms"] / 1000,
                        "in": p["usage"]["input_tokens"],
                        "out": p["usage"]["output_tokens"],
                        "src": p["usage"]["source"],
                        "finish": p.get("finish_reason"),
                    }
                )
    return out


def per_agent(calls: list[dict]) -> dict:
    g: dict[str, list[dict]] = defaultdict(list)
    for c in calls:
        g[f"{c['cond']}/{c['role']}"].append(c)
    return {
        k: {
            **_pct([c["lat"] for c in v]),
            "input_tokens": sum(c["in"] for c in v),
            "output_tokens": sum(c["out"] for c in v),
            "usage_sources": dict(Counter(c["src"] for c in v)),
            "finish_reasons": dict(Counter(str(c["finish"]) for c in v)),
        }
        for k, v in sorted(g.items())
    }


def tables(runs: list, dom: dict, seed: int) -> dict:
    out: dict = {}
    conds = sorted({r.condition_id for r in runs})
    for c in conds:
        for d in ("all", "math", "qa", "code"):
            rs = [r for r in runs if r.condition_id == c and (d == "all" or dom[r.task_id] == d)]
            if not rs:
                continue
            m = _group_metrics(rs, seed)
            m["latency_s"] = _pct([r.latency_ms / 1000 for r in rs])
            m["truncated_runs"] = sum(1 for r in rs if r.termination_reason == "truncated")
            out[f"{c}/{d}"] = m
    out["paired"] = {
        label: {
            d: paired([r for r in runs if d == "all" or dom[r.task_id] == d], a, b, seed)
            for d in ("all", "math", "qa", "code")
        }
        for a, b, label in PAIRS
    }
    out["verifier"] = {
        d: verifier([r for r in runs if d == "all" or dom[r.task_id] == d])
        for d in ("all", "math", "qa", "code")
    }
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    exp = load_experiment(a.config)
    seed = exp.config.seed
    dirs = status_dirs(exp)
    main_runs = effective_results(dirs[0])
    rep_runs = [r for d in dirs[1:] for r in effective_results(d)]
    dom = {}
    for line in Path(exp.config.tasks.tasks_path).read_text(encoding="utf-8").splitlines():
        t = json.loads(line)
        dom[t["task_id"]] = t["domain"]
    subsets = {
        "heldout_qualification": load_subset_ids(SPLIT, "heldout_qualification"),
        "prompt_dev": load_subset_ids(SPLIT, "prompt_dev"),
        "all_pilot": frozenset(dom),
    }
    report: dict = {
        "config_hash": exp.config_hash,
        "namespace": str(exp.namespace_dir),
        "main_runs": len(main_runs),
        "replay_runs": len(rep_runs),
        "subsets": {},
    }
    for name, ids in subsets.items():
        rs = [r for r in main_runs if r.task_id in ids]
        report["subsets"][name] = {"tasks": len(ids), "runs": len(rs), **tables(rs, dom, seed)}
    # budget comparison B1 vs B3 (actual calls, tokens, latency)
    calls = trace_calls(dirs[0])
    report["per_agent"] = per_agent(calls)
    budget = {}
    for c in ("b0_single", "b1_single_sc3", "b2_planner_executor", B3):
        rs = [r for r in main_runs if r.condition_id == c]
        n = len(rs) or 1
        budget[c] = {
            "runs": len(rs),
            "calls_mean": sum(r.agent_calls for r in rs) / n,
            "input_tokens_mean": sum(r.usage.server_reported_input for r in rs) / n,
            "output_tokens_mean": sum(r.usage.server_reported_output for r in rs) / n,
            "latency_s": _pct([r.latency_ms / 1000 for r in rs]),
        }
    report["budget"] = budget
    if rep_runs:
        src = {r.run_id: r for r in main_runs}
        lineage = {
            "replays": len(rep_runs),
            "unique_replay_ids": len({r.run_id for r in rep_runs}),
            "parents_found": sum(1 for r in rep_runs if r.replay_of in src),
            "parents_are_b3": sum(
                1 for r in rep_runs if r.replay_of in src and src[r.replay_of].condition_id == B3
            ),
            "distinct_parents": len({r.replay_of for r in rep_runs}),
        }
        trans = Counter()
        ans = Counter()
        for r in rep_runs:
            s = src.get(r.replay_of)
            if s is None:
                continue
            a_, b_ = _success(s), _success(r)
            if a_ is not None and b_ is not None:
                trans[f"{'S' if a_ else 'F'}->{'S' if b_ else 'F'}"] += 1
            ans["identical" if _norm(s.final_answer) == _norm(r.final_answer) else "different"] += 1
        rep_calls = []
        for d in dirs[1:]:
            rep_calls += trace_calls(d)
        report["replay"] = {
            "lineage": lineage,
            "agreement": {
                sub: replay_agreement(
                    [r for r in main_runs if r.task_id in ids],
                    [r for r in rep_runs if r.task_id in ids],
                    dom,
                )
                for sub, ids in subsets.items()
            },
            "success_transitions": dict(trans),
            "final_answer_normalized": dict(ans),
            "verifier_decision_agreement": sum(
                1
                for r in rep_runs
                if r.replay_of in src and src[r.replay_of].verifier_decision == r.verifier_decision
            ),
            "marginal_cost": {
                "calls": sum(r.agent_calls for r in rep_runs),
                "input_tokens": sum(r.usage.server_reported_input for r in rep_runs),
                "output_tokens": sum(r.usage.server_reported_output for r in rep_runs),
                "unavailable_calls": sum(r.usage.unavailable_calls for r in rep_runs),
                "latency_s": _pct([r.latency_ms / 1000 for r in rep_runs]),
            },
            "per_agent": per_agent(rep_calls),
        }
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "e0_analysis.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps({"written": str(out / "e0_analysis.json"), "main_runs": len(main_runs)}))


if __name__ == "__main__":
    main()
