"""P5-B04 main-study sizing from the v2 dev pilot (preliminary; docs/p5_main_study_sizing.md).

Inputs are *measured* pilot quantities: discordance rates, applicability, task-level clustering,
per-call tokens, throughput and storage. The effect size is **not** taken from the pilot. Each
estimand is evaluated under three scenarios with assumed placebo-adjusted effects δ and
intra-task correlations ρ.

Model: per pair (injected vs identity, same source), d = success(identity) − success(injected)
∈ {−1, 0, 1}. Placebo-adjusted estimand Δ = E[d_fault] − E[d_placebo]. With n_eff = n / DE,
DE = 1 + (m − 1)ρ, m = pairs per task, Var(d) ≈ p_disc − δ²:
    SE(Δ) = sqrt((p_f − δ²)/n_eff_f + p_p/n_eff_p)
Power = Φ(δ/SE − z_{1−α/2}), with α Holm-adjusted for the first test (α/k, the worst case) over
k primary hypotheses. Solve for the tasks T (with R source repetitions per task) for power ≥ 0.80.

    uv run python scripts/p5_sizing.py --analysis results/tables/p5/p5_analysis.json --out DIR
"""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import NormalDist

N = NormalDist()
K_PRIMARY = 3
ALPHA = 0.05
POWER = 0.80
AVAILABLE = {"math": 100, "qa": 100}  # main-candidate fault_core tasks per domain


def icc(per_task: dict[str, list[float]]) -> float:
    """One-way ANOVA ICC of the paired differences, truncated to [0, 1]."""
    groups = [v for v in per_task.values() if len(v) >= 2]
    if len(groups) < 2:
        return 0.0
    k = sum(len(g) for g in groups) / len(groups)
    grand = sum(sum(g) for g in groups) / sum(len(g) for g in groups)
    msb = sum(len(g) * (sum(g) / len(g) - grand) ** 2 for g in groups) / (len(groups) - 1)
    msw = sum(sum((x - sum(g) / len(g)) ** 2 for x in g) for g in groups) / sum(
        len(g) - 1 for g in groups
    )
    if msb + (k - 1) * msw == 0:
        return 0.0
    return max(0.0, min(1.0, (msb - msw) / (msb + (k - 1) * msw)))


def power(delta: float, pf: float, pp: float, n: float, m: float, rho: float) -> float:
    de = 1 + (m - 1) * rho
    var = max(pf - delta**2, 1e-9) / (n / de) + pp / (n / de)
    z = N.inv_cdf(1 - ALPHA / K_PRIMARY / 2)
    return N.cdf(delta / math.sqrt(var) - z)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--analysis", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    d = json.loads(Path(a.analysis).read_text())
    recs = d["branches"]

    def pairs(pred):
        g = [r for r in recs if pred(r) and r["final_ok"] is not None and r["id_ok"] is not None]
        per = defaultdict(list)
        for r in g:
            per[r["task_id"]].append(float(r["id_ok"]) - float(r["final_ok"]))
        disc = sum(1 for r in g if r["id_ok"] != r["final_ok"]) / max(1, len(g))
        net = sum(float(r["id_ok"]) - float(r["final_ok"]) for r in g) / max(1, len(g))
        return {
            "n": len(g),
            "p_disc": round(disc, 4),
            "net": round(net, 4),
            "icc": round(icc(per), 3),
        }

    est = {
        "H1_F2_L2": pairs(lambda r: r["kind"] == "F2" and r["loc"] == "L2"),
        "H2_F2_L1_full": pairs(lambda r: r["kind"] == "F2" and r["loc"] == "L1"),
        "H3_F1_L1_restricted": pairs(
            lambda r: r["kind"] == "F1" and r["loc"] == "L1" and r["ctx"] == "restricted"
        ),
        "S_F1_L1_full": pairs(
            lambda r: r["kind"] == "F1" and r["loc"] == "L1" and r["ctx"] == "full"
        ),
        "S_F1_L2": pairs(lambda r: r["kind"] == "F1" and r["loc"] == "L2"),
        "placebo_all": pairs(lambda r: r["kind"] == "P0"),
    }
    pp = est["placebo_all"]["p_disc"]
    # applicability per estimand from the pilot manifest summary
    ap_tab = d["applicability_by_domain"]

    def applic(prefixes):
        k = [v for key, v in ap_tab.items() if any(key.startswith(p) for p in prefixes)]
        return sum(x[0] for x in k) / max(1, sum(x[1] for x in k))

    app = {
        "H1_F2_L2": applic(["F2/L2/full"]),
        "H2_F2_L1_full": applic(["F2/L1/full"]),
        "H3_F1_L1_restricted": applic(["F1/L1/restricted"]),
    }
    # severities per estimand in the grid (pairs per source)
    cells_per_source = {"H1_F2_L2": 2, "H2_F2_L1_full": 2, "H3_F1_L1_restricted": 2}
    scenarios = {
        "conservative": {"delta": 0.05, "rho": 0.30, "disc_inflation": 1.25},
        "expected": {"delta": 0.10, "rho": 0.15, "disc_inflation": 1.0},
        "optimistic": {"delta": 0.15, "rho": 0.05, "disc_inflation": 1.0},
        # sensitivity: expected effect, but each estimand's own pilot ICC (noisy, n <= 59)
        "expected_pilot_icc": {"delta": 0.10, "rho": None, "disc_inflation": 1.0},
    }
    sizing: dict = {}
    for name, sc in scenarios.items():
        sizing[name] = {}
        for h in ("H1_F2_L2", "H2_F2_L1_full", "H3_F1_L1_restricted"):
            pf = min(1.0, max(est[h]["p_disc"], pp + sc["delta"]) * sc["disc_inflation"])
            rho = est[h]["icc"] if sc["rho"] is None else sc["rho"]
            rows = {}
            for R in (1, 3, 5):
                m = R * cells_per_source[h] * app[h]  # applicable pairs per task
                need = None
                for T in range(10, 2001, 2):
                    if power(sc["delta"], pf, pp * sc["disc_inflation"], T * m, m, rho) >= POWER:
                        need = T
                        break
                rows[f"R{R}"] = {
                    "tasks_needed": need,
                    "feasible_with_200": need is not None and need <= sum(AVAILABLE.values()),
                    "power_at_200_tasks": round(
                        power(sc["delta"], pf, pp * sc["disc_inflation"], 200 * m, m, rho), 3
                    ),
                }
            sizing[name][h] = {"p_disc_fault": round(pf, 3), "rho": round(rho, 3), **rows}
    # resources for the candidate design (200 tasks, R=3, v2 grid of 20 cells per source)
    res = d["resources"]
    exec_branches = res["branches"]
    sources_pilot = 36
    br_per_source = exec_branches / sources_pilot
    calls_per_branch = res["calls"] / exec_branches
    budget = {}
    for R in (1, 3, 5):
        S = 200 * R
        src_calls = S * 3
        br = S * br_per_source
        calls = br * calls_per_branch
        total = src_calls + calls
        budget[f"R{R}"] = {
            "source_runs": S,
            "branches": round(br),
            "model_calls": round(total),
            "input_tokens_M": round(total * res["per_call_mean_in"] / 1e6, 2),
            "output_tokens_M": round(total * res["per_call_mean_out"] / 1e6, 2),
            "gpu_wall_min_at_pilot_rate": round(total / (956 / 224) / 60, 1),
            "storage_GB_traces": round((br + S) * res["trace_bytes"] / exec_branches / 1e9, 2),
        }
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {
        "assumptions": {
            "k_primary": K_PRIMARY,
            "alpha_family": ALPHA,
            "holm_worst_case_alpha": ALPHA / K_PRIMARY,
            "power": POWER,
            "available_tasks": AVAILABLE,
            "pilot_throughput_calls_per_s": round(956 / 224, 2),
            "branches_per_source_pilot": round(br_per_source, 2),
            "calls_per_branch_pilot": round(calls_per_branch, 3),
            "scenarios": scenarios,
            "applicability_pilot": {k: round(v, 3) for k, v in app.items()},
        },
        "pilot_estimands": est,
        "sizing": sizing,
        "budget_200_tasks": budget,
    }
    (out / "p5_sizing.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
