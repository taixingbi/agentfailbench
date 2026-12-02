"""P6-B04: power sensitivity and resource reconciliation for the frozen main-study design.

Replaces the P5 sizing model (`scripts/p5_sizing.py`, kept unchanged) with one that matches the
frozen estimand (`docs/p6_preregistration.md` §6):
- The analysis unit is the **task**: D_t is the mean over a task's applicable pairs of
  (placebo-arm success − fault success). Clustering by repetition and severity, applicability
  (pairs per task) and pair-level correlation are therefore inside the task-level SD σ_T,
  measured on the pilot at the **same R = 3** as the main design.
- Power for a two-sided level-α' test on n tasks: Φ(δ·√n / σ_T − z_{1−α'/2}), with α' = .025
  (Holm worst case over 2 primaries) and α' = .05 (Holm second step / best case).
- Uncertainty in σ_T is propagated through: the point estimate; one-sided 80% and 95% upper
  confidence bounds (χ², df = tasks − 1); the 90th percentile of a task bootstrap; and a ×1.25
  inflation for a difficulty shift.
- Missing or indeterminate measurements: task loss of 0, 5 and 10%.
- Domain composition: pooled σ_T, plus a stratified σ for a fixed 100/100 GSM8K/HotpotQA split
  with per-domain pilot applicability.

Effect sizes δ ∈ {.05, .10, .15, .20} are ASSUMED, not pilot estimates. Reads the pilot records
and E0 metrics only; never calls a model.

    uv run python scripts/p6_power.py --out results/tables/p6/p6_power.json
"""

from __future__ import annotations

import argparse
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import NormalDist

from multiagentfailbench.experiments.confirmatory import (
    fault_pairs,
    interaction_pairs,
    task_means,
)

N = NormalDist()
PILOT = Path("results/tables/p5/p5_analysis.json")
E0_METRICS = Path("results/raw/e0_pilot/99487b39ef44/metrics.json")
DELTAS = (0.05, 0.10, 0.15, 0.20)
TASKS = {"math": 100, "qa": 100}
SOURCES = 600  # 200 tasks × R = 3
PILOT_SOURCES = 36
MAX_TOKENS = 768
SEED = 20261202


def sd(v):
    m = sum(v) / len(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))


def chi2_quantile(p: float, df: int) -> float:
    """Wilson–Hilferty approximation (adequate for the df ≥ 8 used here)."""
    z = N.inv_cdf(p)
    return df * (1 - 2 / (9 * df) + z * math.sqrt(2 / (9 * df))) ** 3


def power(delta, sigma, n, alpha):
    return N.cdf(delta * math.sqrt(n) / sigma - N.inv_cdf(1 - alpha / 2))


def mde(sigma, n, alpha, pw=0.80):
    return (N.inv_cdf(1 - alpha / 2) + N.inv_cdf(pw)) * sigma / math.sqrt(n)


def sigma_scenarios(tm: dict[str, float]) -> dict[str, float]:
    v = list(tm.values())
    s = sd(v)
    df = len(v) - 1
    rng = random.Random(SEED)
    boots = sorted(sd([v[rng.randrange(len(v))] for _ in v]) for _ in range(4000))
    return {
        "pilot_point": s,
        "upper_80_chi2": s * math.sqrt(df / chi2_quantile(0.20, df)),
        "upper_95_chi2": s * math.sqrt(df / chi2_quantile(0.05, df)),
        "bootstrap_p90": boots[int(0.9 * len(boots))],
        "point_x1.25_difficulty_shift": s * 1.25,
    }


def analyse(name, pairs, recs_all_tasks, domain_of):
    tm = task_means(pairs)
    pilot_tasks = {t for t in recs_all_tasks}
    q_app = len(tm) / len(pilot_tasks)
    by_dom = defaultdict(list)
    for t, v in tm.items():
        by_dom[domain_of[t]].append(v)
    app_dom = {d: len(by_dom[d]) / sum(1 for t in pilot_tasks if domain_of[t] == d) for d in TASKS}
    sig = sigma_scenarios(tm)
    # stratified: per-domain SDs with a fixed 100/100 split and per-domain applicability
    n_dom = {d: TASKS[d] * app_dom[d] for d in TASKS}
    n_tot = sum(n_dom.values())
    strat = None
    if all(len(by_dom[d]) >= 2 for d in TASKS):
        var = sum(n_dom[d] * sd(by_dom[d]) ** 2 for d in TASKS) / n_tot**2
        strat = math.sqrt(var * n_tot)  # equivalent per-task σ at n_tot tasks
    sig["stratified_by_domain"] = strat
    rows = {}
    for sname, s in sig.items():
        if s is None:
            continue
        rows[sname] = {"sigma_T": round(s, 4)}
        for loss in (0.0, 0.05, 0.10):
            n = round(n_tot * (1 - loss))
            key = f"loss{int(loss * 100)}"
            rows[sname][key] = {
                "tasks": n,
                "power_holm_worst_alpha_.025": {
                    str(d): round(power(d, s, n, 0.025), 3) for d in DELTAS
                },
                "power_alpha_.05": {str(d): round(power(d, s, n, 0.05), 3) for d in DELTAS},
                "mde80_alpha_.025": round(mde(s, n, 0.025), 4),
                "mde80_alpha_.05": round(mde(s, n, 0.05), 4),
            }
    vals = list(tm.values())
    return {
        "pilot": {
            "tasks_with_pairs": len(tm),
            "pilot_tasks": len(pilot_tasks),
            "applicability_task_level": round(q_app, 3),
            "applicability_task_level_by_domain": {d: round(x, 3) for d, x in app_dom.items()},
            "pairs": len(pairs),
            "pairs_per_task_mean": round(len(pairs) / max(1, len(tm)), 2),
            "pilot_effect_estimate_DEV_ONLY": round(sum(vals) / len(vals), 4),
            "sd_by_domain": {
                d: round(sd(by_dom[d]), 4) if len(by_dom[d]) > 1 else None for d in TASKS
            },
        },
        "expected_tasks_main": round(n_tot, 1),
        "scenarios": rows,
    }


def resources(recs, e0):
    cell_n = Counter()
    cell_calls = Counter()
    cell_in = Counter()
    cell_out = Counter()
    for r in recs:
        c = (r["kind"], r["loc"], r["ctx"], r["sev"], r.get("variant"))
        cell_n[c] += 1
        cell_calls[c] += r["calls"]
        cell_in[c] += r["in"]
        cell_out[c] += r["out"]
    scale = SOURCES / PILOT_SOURCES
    cells = {}
    for c in sorted(cell_n, key=str):
        cells["/".join(str(x) for x in c)] = {
            "pilot_executed": cell_n[c],
            "pilot_applicability": round(cell_n[c] / PILOT_SOURCES, 3),
            "expected_branches": round(cell_n[c] * scale, 1),
            "expected_calls": round(cell_calls[c] * scale, 1),
        }
    br = sum(cell_n.values()) * scale
    calls_br = sum(cell_calls.values()) * scale
    in_br = sum(cell_in.values()) * scale
    out_br = sum(cell_out.values()) * scale
    g = e0["groups"]
    src_in = sum(
        TASKS[d]
        * 3
        * g[f"{d}/b3_planner_executor_verifier"]["usage"]["server_reported"]["mean_input_per_run"]
        for d in TASKS
    )
    src_out = sum(
        TASKS[d]
        * 3
        * g[f"{d}/b3_planner_executor_verifier"]["usage"]["server_reported"]["mean_output_per_run"]
        for d in TASKS
    )
    src_calls = SOURCES * 3
    nominal_cells = 20
    nominal_branch_calls_per_source = 12 * 2 + 8 * 1
    total_calls = src_calls + calls_br
    pilot_rate = 956 / 224  # P5 resume session: calls per second at concurrency 8
    e0_rate = 2.45
    return {
        "accounting_rule": (
            "Source runs (clean B3 chains) are counted once, as source runs. Identity branches are "
            "separate re-executions of the downstream agents and are counted as branches. No call "
            "is counted in both."
        ),
        "source_runs": {
            "runs": SOURCES,
            "calls_max": src_calls,
            "input_tokens_est": round(src_in),
            "output_tokens_est": round(src_out),
            "basis": "E0 B3 server_reported mean tokens per run, per domain (pilot tasks)",
        },
        "branches": {
            "nominal_cells_per_source": nominal_cells,
            "nominal_branches": SOURCES * nominal_cells,
            "nominal_calls_max": SOURCES * nominal_branch_calls_per_source,
            "expected_branches": round(br),
            "expected_calls": round(calls_br),
            "expected_input_tokens": round(in_br),
            "expected_output_tokens": round(out_br),
            "basis": (
                "P5 pilot executed branches, calls and server_reported tokens per cell × 600/36"
            ),
        },
        "totals": {
            "expected_calls": round(total_calls),
            "hard_ceiling_calls": src_calls + SOURCES * nominal_branch_calls_per_source,
            "expected_input_tokens_M": round((src_in + in_br) / 1e6, 2),
            "expected_output_tokens_M": round((src_out + out_br) / 1e6, 2),
            "output_token_ceiling_M": round(
                (src_calls + SOURCES * nominal_branch_calls_per_source) * MAX_TOKENS / 1e6, 2
            ),
            "stop_threshold_calls_(+25%)": round(total_calls * 1.25),
        },
        "gpu_wall_clock_min": {
            "sources_at_e0_rate": round(src_calls / e0_rate / 60, 1),
            "branches_at_pilot_rate": round(calls_br / pilot_rate / 60, 1),
            "branches_at_e0_rate": round(calls_br / e0_rate / 60, 1),
            "total_low": round((src_calls / e0_rate + calls_br / pilot_rate) / 60, 1),
            "total_high": round((src_calls + calls_br) / e0_rate / 60, 1),
            "basis": (
                "measured rates at concurrency 8: E0 2.45 calls/s (3-call chains); "
                "P5 resume 4.27 calls/s (1-2 call branches)"
            ),
        },
        "storage_GB": round(
            (br + SOURCES) * 22_130 / 1e9, 2
        ),  # P5 mean trace size 13,388,982 B / 605 branches
        "per_cell": cells,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    d = json.loads(PILOT.read_text())
    recs = d["branches"]
    domain_of = {r["task_id"]: r["domain"] for r in recs}
    all_tasks = sorted(domain_of)
    est = {}
    for hid, loc in (("H1_F2_L2", "L2"), ("H2_F2_L1_full", "L1")):
        pairs, _ = fault_pairs(
            recs,
            kind="F2",
            loc=loc,
            ctx="full",
            severities=["S1", "S2"],
            reference="placebo",
            placebo_variants=["a", "b", "c"],
        )
        est[hid] = analyse(hid, pairs, all_tasks, domain_of)
    pairs, _ = interaction_pairs(recs, severities=["S1", "S2"], reference="identity")
    est["S1_F1_interaction"] = analyse("S1", pairs, all_tasks, domain_of)
    report = {
        "label": "P6-B04 power sensitivity. Inputs: DEV pilot v2 (12 tasks, R=3). Effects assumed.",
        "inputs": {"pilot": str(PILOT), "e0_metrics": str(E0_METRICS)},
        "deltas_assumed": DELTAS,
        "available_tasks": TASKS,
        "estimands": est,
        "resources": resources(recs, json.loads(E0_METRICS.read_text())),
    }
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1) + "\n")
    for k, v in est.items():
        print(k, json.dumps(v["pilot"]), v["expected_tasks_main"])
        for s, row in v["scenarios"].items():
            r0 = row["loss0"]
            r10 = row["loss10"]
            print(
                f"  {s:30s} σ={row['sigma_T']:.3f} n={r0['tasks']} "
                f"pw.025={r0['power_holm_worst_alpha_.025']} mde.025={r0['mde80_alpha_.025']} "
                f"| loss10 mde.025={r10['mde80_alpha_.025']}"
            )
    print(json.dumps({k: v for k, v in report["resources"].items() if k != "per_cell"}, indent=1))


if __name__ == "__main__":
    main()
