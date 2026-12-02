"""P10-B02 cross-model replication comparison (descriptive). No model calls.

Inputs: P7 frozen-plan output and records (Qwen) and the same for Mistral (produced by the frozen
extractor + frozen plan, unchanged). Reports, per estimand, both estimates, the replication verdict
(frozen decision rule on Mistral) and the Qwen - Mistral difference over tasks applicable for both
models (task bootstrap, B=10000). Also placebo churn and verifier-induced degradation per model.

    uv run python scripts/p10_replication.py --out results/tables/p10/p10_replication.json
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from multiagentfailbench.experiments.confirmatory import (
    fault_pairs,
    interaction_pairs,
    task_means,
)

Q = ("results/tables/p7/p7_confirmatory.json", "results/tables/p7/records/p5_analysis.json")
M = ("results/tables/p10/replication/p10_confirmatory.json",
     "results/tables/p10/replication/records/p5_analysis.json")
SEED = 20261218
NB = 10000


def boot_diff(a: dict, b: dict):
    ts = sorted(set(a) & set(b))
    d = [a[t] - b[t] for t in ts]
    if not d:
        return None
    rng = random.Random(SEED)
    bs = sorted(sum(d[rng.randrange(len(d))] for _ in d) / len(d) for _ in range(NB))
    return {"est": round(sum(d) / len(d), 4), "tasks": len(d),
            "ci95": [round(bs[int(.025 * (NB - 1))], 4), round(bs[int(.975 * (NB - 1))], 4)]}


def tm(recs, est):
    if est == "S1":
        p, _ = interaction_pairs(recs, severities=["S1", "S2"], reference="identity")
    else:
        loc = "L2" if est == "H1" else "L1"
        p, _ = fault_pairs(recs, kind="F2", loc=loc, ctx="full", severities=["S1", "S2"],
                           reference="placebo", placebo_variants=["a", "b", "c"])
    return task_means(p)


def vid(recs, kind, loc):
    rs = [r for r in recs if r["kind"] == kind and r["loc"] == loc and r["ctx"] == "full"
          and r["cand_ok"] is not None and r["final_ok"] is not None]
    c = [r for r in rs if r["cand_ok"]]
    i = [r for r in rs if not r["cand_ok"]]
    return {"n_correct_cand": len(c),
            "C_to_I": round(sum(1 for r in c if not r["final_ok"]) / len(c), 4) if c else None,
            "n_wrong_cand": len(i),
            "I_to_C": round(sum(1 for r in i if r["final_ok"]) / len(i), 4) if i else None}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    qc, qr = (json.loads(Path(p).read_text()) for p in Q)
    mc, mr = (json.loads(Path(p).read_text()) for p in M)
    qb, mb = qr["branches"], mr["branches"]
    out = {"label": "P10-B02 cross-model replication (Mistral) vs P7 (Qwen); frozen plan applied unchanged"}
    for h in ("H1", "H2"):
        q, m = qc["primary"][h], mc["primary"][h]
        out[h] = {
            "qwen": {k: q["primary_fault_vs_placebo"][k] for k in ("estimate", "ci95", "tasks", "pairs")}
            | {"holm_p": q["holm_adjusted_p"], "supported": q["supported"]},
            "mistral": {k: m["primary_fault_vs_placebo"][k] for k in ("estimate", "ci95", "tasks", "pairs")}
            | {"holm_p": m["holm_adjusted_p"], "supported": m["supported"]},
            "replicates_frozen_rule": m["supported"],
            "mistral_clean_vs_fault": m["clean_vs_fault"]["estimate"],
            "mistral_clean_vs_placebo": {k: m["clean_vs_placebo"][k] for k in ("estimate", "ci95")},
            "mistral_by_domain": m["primary_fault_vs_placebo"]["by_domain"],
            "qwen_minus_mistral_common_tasks": boot_diff(tm(qb, h), tm(mb, h)),
            "mistral_propagation": m["propagation"],
        }
    s_q = qc["secondary"]["S1_F1_context_interaction"]
    s_m = mc["secondary"]["S1_F1_context_interaction"]
    out["S1"] = {
        "qwen": {k: s_q[k]["estimate"] for k in s_q},
        "mistral": {k: {"estimate": s_m[k]["estimate"], "ci95": s_m[k]["ci95"], "tasks": s_m[k]["tasks"]} for k in s_m},
        "replicates": bool(s_m["interaction_vs_identity"]["ci95"] and s_m["interaction_vs_identity"]["ci95"][0] > 0),
        "qwen_minus_mistral_common_tasks": boot_diff(tm(qb, "S1"), tm(mb, "S1")),
    }
    out["placebo_churn"] = {
        "qwen": qr["placebo"]["P0/all"]["correctness_change_rate"],
        "mistral": mr["placebo"]["P0/all"]["correctness_change_rate"],
    }
    out["verifier_induced_degradation"] = {
        mdl: {f"{k}/{loc}": vid(recs, k, loc) for k in ("identity", "P0", "F2") for loc in ("L1", "L2")}
        for mdl, recs in (("qwen", qb), ("mistral", mb))
    }
    out["applicability"] = {
        "qwen_branches": qr["resources"]["branches"], "mistral_branches": mr["resources"]["branches"],
        "qwen_calls": qr["resources"]["calls"], "mistral_calls": mr["resources"]["calls"],
        "mistral_terminations": mr["resources"]["terminations"],
    }
    Path(a.out).write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print(json.dumps({h: {"qwen": out[h]["qwen"]["estimate"], "mistral": out[h]["mistral"]["estimate"],
                          "replicates": out[h]["replicates_frozen_rule"]} for h in ("H1", "H2")}))


if __name__ == "__main__":
    main()
