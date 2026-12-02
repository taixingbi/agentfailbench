"""P8 exploratory analyses B01-B04 and B06 (docs/p8_plan.md §3). No model calls.

    uv run python scripts/p8_analysis.py --records results/tables/p8/p8_records.json \
        --ml results/tables/p8/p8_ml.json --p7 results/tables/p7/p7_records.json \
        --out results/tables/p8/p8_analysis.json

Conventions: 95% CIs are task-cluster percentile bootstraps (B = 2000, seed 20261208). Thresholds
and policy choices are fitted on p8_dev only and then applied unchanged to p8_eval. P7 data are
re-analysed descriptively and labelled EXPLORATORY (P7 data).
"""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from multiagentfailbench.experiments.confirmatory import fault_pairs, summarize

SEED = 20261208
B = 2000
ACTIONS = {"keep": 0, "reverify": 1, "retry": 2, "replan": 3}


# --------------------------------------------------------------------------- utilities
def cluster_ratio(rows, num, den, key="task_id"):
    """Pooled ratio sum(num)/sum(den) with a task-cluster bootstrap CI."""
    by = defaultdict(lambda: [0.0, 0.0])
    for r in rows:
        d = den(r)
        if d:
            by[r[key]][0] += num(r)
            by[r[key]][1] += d
    tasks = sorted(by)
    tot_n = sum(by[t][0] for t in tasks)
    tot_d = sum(by[t][1] for t in tasks)
    if not tot_d:
        return {"est": None, "n": 0, "ci95": None}
    rng = random.Random(SEED)
    bs = []
    for _ in range(B):
        s = [tasks[rng.randrange(len(tasks))] for _ in tasks]
        dn = sum(by[t][1] for t in s)
        if dn:
            bs.append(sum(by[t][0] for t in s) / dn)
    bs.sort()
    return {
        "est": round(tot_n / tot_d, 4),
        "num": round(tot_n, 3),
        "n": round(tot_d, 3),
        "tasks": len(tasks),
        "ci95": [
            round(bs[int(0.025 * (len(bs) - 1))], 4),
            round(bs[int(0.975 * (len(bs) - 1))], 4),
        ],
    }


def mean_ci(rows, f, key="task_id"):
    return cluster_ratio(rows, f, lambda r: 1)


def paired_diff(rows_a, rows_b, key=("task_id", "rep")):
    """Task-level paired difference mean(a) - mean(b) over matching (task, rep) units."""
    a = {tuple(r[k] for k in key): r for r in rows_a}
    b = {tuple(r[k] for k in key): r for r in rows_b}
    per = defaultdict(list)
    for k in sorted(set(a) & set(b)):
        if a[k]["ok"] is None or b[k]["ok"] is None:
            continue
        per[k[0]].append(float(a[k]["ok"]) - float(b[k]["ok"]))
    tm = [sum(v) / len(v) for v in per.values()]
    if not tm:
        return None
    rng = random.Random(SEED)
    bs = sorted(sum(tm[rng.randrange(len(tm))] for _ in tm) / len(tm) for _ in range(B))
    return {
        "est": round(sum(tm) / len(tm), 4),
        "tasks": len(tm),
        "ci95": [round(bs[int(0.025 * (B - 1))], 4), round(bs[int(0.975 * (B - 1))], 4)],
    }


def auroc(pos_scores, neg_scores):
    if not pos_scores or not neg_scores:
        return None
    allv = sorted([(v, 1) for v in pos_scores] + [(v, 0) for v in neg_scores])
    ranks, i = {}, 0
    rk = [0.0] * len(allv)
    while i < len(allv):
        j = i
        while j + 1 < len(allv) and allv[j + 1][0] == allv[i][0]:
            j += 1
        for k in range(i, j + 1):
            rk[k] = (i + j) / 2 + 1
        i = j + 1
    rsum = sum(r for r, (_, lab) in zip(rk, allv, strict=True) if lab == 1)
    n1, n0 = len(pos_scores), len(neg_scores)
    del ranks
    return round((rsum - n1 * (n1 + 1) / 2) / (n1 * n0), 4)


def brier_ece(pairs, bins=10):
    pairs = [(p, y) for p, y in pairs if p is not None and y is not None]
    if not pairs:
        return None
    brier = sum((p - y) ** 2 for p, y in pairs) / len(pairs)
    ece = 0.0
    curve = []
    for i in range(bins):
        lo, hi = i / bins, (i + 1) / bins
        sel = [(p, y) for p, y in pairs if lo <= p < hi or (i == bins - 1 and p == 1.0)]
        if sel:
            mp = sum(p for p, _ in sel) / len(sel)
            fy = sum(y for _, y in sel) / len(sel)
            ece += len(sel) / len(pairs) * abs(mp - fy)
            curve.append(
                {"bin": [lo, hi], "n": len(sel), "mean_p": round(mp, 4), "frac": round(fy, 4)}
            )
    return {"n": len(pairs), "brier": round(brier, 4), "ece": round(ece, 4), "curve": curve}


# --------------------------------------------------------------------------- B01
def verifier_profile(rows, cand, fin, dec, dom=None):
    """rows: dicts with task_id plus cand/fin booleans and decision."""
    rs = [r for r in rows if cand(r) is not None and fin(r) is not None]
    if dom:
        rs = [r for r in rs if r["domain"] == dom]
    t = Counter(("C" if cand(r) else "I") + "->" + ("C" if fin(r) else "I") for r in rs)
    d = Counter(dec(r) or "none" for r in rs)
    out = {
        "n": len(rs),
        "transitions": dict(sorted(t.items())),
        "decisions": dict(sorted(d.items())),
        "C_to_I_rate_given_C": cluster_ratio(rs, lambda r: not fin(r), lambda r: bool(cand(r))),
        "I_to_C_rate_given_I": cluster_ratio(rs, lambda r: bool(fin(r)), lambda r: not cand(r)),
        "false_acceptance_incorrect_among_accepts": cluster_ratio(
            rs, lambda r: not cand(r), lambda r: dec(r) == "accept"
        ),
        "miss_rate_accepts_among_incorrect": cluster_ratio(
            rs, lambda r: dec(r) == "accept", lambda r: not cand(r)
        ),
        "false_flag_correct_among_flagged": cluster_ratio(
            rs, lambda r: bool(cand(r)), lambda r: dec(r) in ("revise", "reject")
        ),
        "unnecessary_revision_flagged_among_correct": cluster_ratio(
            rs, lambda r: dec(r) in ("revise", "reject"), lambda r: bool(cand(r))
        ),
        "detection_failure_among_incorrect": cluster_ratio(
            rs, lambda r: dec(r) == "accept", lambda r: not cand(r)
        ),
        "correction_failure_among_flagged_incorrect": cluster_ratio(
            rs,
            lambda r: not fin(r),
            lambda r: (not cand(r)) and dec(r) in ("revise", "reject"),
        ),
    }
    return out


def b01(S, P7):
    out = {"label": "B01 verifier failure mechanisms (EXPLORATORY)"}
    st = [s for s in S if s["y_c0"] is not None and s["y_keep"] is not None]
    dec = lambda r: (  # noqa: E731
        "accept"
        if r["obs_decision_accept"]
        else "revise"
        if r["obs_decision_revise"]
        else "reject"
        if r["obs_decision_reject"]
        else None
    )
    out["p8_states"] = {
        "all": verifier_profile(st, lambda r: r["y_c0"], lambda r: r["y_keep"], dec),
        **{
            d: verifier_profile(st, lambda r: r["y_c0"], lambda r: r["y_keep"], dec, d)
            for d in ("math", "qa")
        },
    }
    # predictors of harmful verification among correct candidates (C->I), P8 all states
    corr = [s for s in st if s["y_c0"]]
    harm = [s for s in corr if not s["y_keep"]]
    ok = [s for s in corr if s["y_keep"]]
    pred = {}
    for f, sign in (
        ("obs_p_cand", -1),
        ("obs_p_final", -1),
        ("obs_det_confidence", -1),
        ("obs_verifier_rationale_chars", 1),
        ("obs_cand_reasoning_chars", 1),
        ("obs_exec_out_tokens", 1),
        ("obs_answer_changed", 1),
    ):
        pv = [sign * s[f] for s in harm if s[f] is not None]
        nv = [sign * s[f] for s in ok if s[f] is not None]
        pred[f] = {"auroc_for_C_to_I": auroc(pv, nv), "n_harm": len(pv), "n_ok": len(nv)}
    out["p8_harm_predictors_among_correct_candidates"] = pred
    if P7 is not None:
        br = P7["branches"]
        prof = {}
        for kind in ("identity", "P0", "F1", "F2"):
            for loc, ctx in (("L1", "full"), ("L2", "full"), ("L1", "restricted")):
                rs = [r for r in br if r["kind"] == kind and r["loc"] == loc and r["ctx"] == ctx]
                if not rs:
                    continue
                prof[f"{kind}/{loc}/{ctx}"] = verifier_profile(
                    rs,
                    lambda r: r.get("cand_ok"),
                    lambda r: r.get("final_ok"),
                    lambda r: r.get("decision"),
                )
        out["p7_branches_EXPLORATORY_P7_data"] = prof
        # propagation vs amplification among F2 branches whose identity branch was correct
        amp = {}
        for loc in ("L1", "L2"):
            rs = [r for r in br if r["kind"] == "F2" and r["loc"] == loc and r["id_ok"]]
            c = Counter(r.get("propagation") or "unlabelled" for r in rs)
            fail = [r for r in rs if r["final_ok"] is False]
            amp[loc] = {
                "identity_correct_branches": len(rs),
                "final_wrong": len(fail),
                "of_which_signature_reproduced_or_transformed": sum(
                    1 for r in fail if r.get("propagation") in ("reproduced", "transformed")
                ),
                "of_which_verifier_induced": sum(
                    1 for r in fail if r.get("propagation") == "verifier_induced_degradation"
                ),
                "of_which_recovery_attempted_incorrect": sum(
                    1 for r in fail if r.get("propagation") == "recovery_attempted_incorrect"
                ),
                "of_which_indeterminate": sum(
                    1 for r in fail if r.get("propagation") == "indeterminate"
                ),
                "categories": dict(sorted(c.items())),
            }
        out["p7_F2_amplification_EXPLORATORY_P7_data"] = amp
    return out


# --------------------------------------------------------------------------- B02
def b02(S):
    out = {"label": "B02 verifier architectures (EXPLORATORY; tau from dev, scored on eval)"}
    st = [s for s in S if s["y_c0"] is not None and s["y_keep"] is not None]
    dev = [s for s in st if s["split"] == "dev"]
    ev = [s for s in st if s["split"] == "eval"]

    def v4(s, tau):
        p = s["obs_p_cand"]
        return s["y_keep"] if (p is not None and p < tau) else s["y_c0"]

    grid = sorted({0.0, 1.01} | {s["obs_p_cand"] for s in dev if s["obs_p_cand"] is not None})
    best = max(grid, key=lambda t: (sum(v4(s, t) for s in dev) / len(dev), t))

    # Youden threshold for detection (incorrect C0 = positive; low p = flag)
    def youden(t):
        pos = [s for s in dev if not s["y_c0"] and s["obs_p_cand"] is not None]
        neg = [s for s in dev if s["y_c0"] and s["obs_p_cand"] is not None]
        tpr = sum(s["obs_p_cand"] < t for s in pos) / max(1, len(pos))
        fpr = sum(s["obs_p_cand"] < t for s in neg) / max(1, len(neg))
        return tpr - fpr

    tau_y = max(grid, key=lambda t: (youden(t), -t))
    out["thresholds_from_dev"] = {"tau_selective_revision": best, "tau_youden_detection": tau_y}

    def cost(s, arm, tau):
        r = s["cost_roles"]
        pe = {
            k: r.get(k, {"in": 0, "out": 0, "lat": 0.0})
            for k in ("planner", "executor", "verifier")
        }
        base_tok = sum(pe[k]["in"] + pe[k]["out"] for k in ("planner", "executor"))
        base_lat = sum(pe[k]["lat"] for k in ("planner", "executor"))
        sc = s["cost_signals"]

        def tok(k):
            return (sc[k]["in"] or 0) + (sc[k]["out"] or 0)

        def lat(k):
            return sc[k]["latency_ms"] or 0.0

        ver_tok = pe["verifier"]["in"] + pe["verifier"]["out"]
        if arm == "V0_none":
            return 2, base_tok, base_lat
        if arm == "V1_rewriting":
            return 3, base_tok + ver_tok, base_lat + pe["verifier"]["lat"]
        if arm == "V2_detection_only":
            return 3, base_tok + tok("det"), base_lat + lat("det")
        if arm == "V3_continuous":
            return 3, base_tok + tok("score_cand"), base_lat + lat("score_cand")
        flag = s["obs_p_cand"] is not None and s["obs_p_cand"] < tau
        return (
            3 + int(flag),
            base_tok + tok("score_cand") + (ver_tok if flag else 0),
            base_lat + lat("score_cand") + (pe["verifier"]["lat"] if flag else 0),
        )

    for name, rows in (("dev", dev), ("eval", ev)):
        res = {}
        arms = {
            "V0_none": lambda s: s["y_c0"],
            "V1_rewriting": lambda s: s["y_keep"],
            "V2_detection_only": lambda s: s["y_c0"],
            "V3_continuous": lambda s: s["y_c0"],
            "V4_selective_revision": lambda s: v4(s, best),
        }
        for arm, f in arms.items():
            cs = [cost(s, arm, best) for s in rows]
            res[arm] = {
                "accuracy": mean_ci(rows, lambda s, f=f: float(f(s))),
                "recovery_I_to_C_given_C0_wrong": cluster_ratio(
                    rows, lambda s, f=f: float(f(s)), lambda s: not s["y_c0"]
                ),
                "harmful_C_to_I_given_C0_correct": cluster_ratio(
                    rows, lambda s, f=f: float(not f(s)), lambda s: bool(s["y_c0"])
                ),
                "mean_calls": round(sum(c[0] for c in cs) / len(cs), 3),
                "mean_tokens": round(sum(c[1] for c in cs) / len(cs), 1),
                "mean_latency_ms_sequential": round(sum(c[2] for c in cs) / len(cs), 1),
            }

        # detection quality (incorrect C0 = positive)
        def det_metrics(score, flag):
            pos = [score(s) for s in rows if not s["y_c0"] and score(s) is not None]
            neg = [score(s) for s in rows if s["y_c0"] and score(s) is not None]
            fl = [s for s in rows if flag(s) is not None]
            return {
                "auroc": auroc(pos, neg),
                "false_acceptance_incorrect_among_accepted": cluster_ratio(
                    fl, lambda s: not s["y_c0"], lambda s: not flag(s)
                ),
                "false_rejection_correct_among_rejected": cluster_ratio(
                    fl, lambda s: bool(s["y_c0"]), lambda s: bool(flag(s))
                ),
                "miss_rate": cluster_ratio(fl, lambda s: not flag(s), lambda s: not s["y_c0"]),
            }

        res["detection"] = {
            "V1_rewriting_flag": det_metrics(
                lambda s: 1 - s["obs_decision_accept"], lambda s: 1 - s["obs_decision_accept"]
            ),
            "V2_detection_only": det_metrics(
                lambda s: None if s["obs_det_confidence"] is None else -s["obs_det_confidence"],
                lambda s: s["obs_det_reject"],
            ),
            "V3_logprob_at_youden_tau": det_metrics(
                lambda s: None if s["obs_p_cand"] is None else -s["obs_p_cand"],
                lambda s: None if s["obs_p_cand"] is None else int(s["obs_p_cand"] < tau_y),
            ),
        }
        res["calibration"] = {
            "logprob_p_cand_vs_c0": brier_ece([(s["obs_p_cand"], s["y_c0"]) for s in rows]),
            "prompted_conf_vs_c0": brier_ece(
                [
                    (
                        None if s["obs_det_confidence"] is None else s["obs_det_confidence"] / 100,
                        s["y_c0"],
                    )
                    for s in rows
                ]
            ),
            "logprob_p_final_vs_final": brier_ece([(s["obs_p_final"], s["y_keep"]) for s in rows]),
        }
        out[name] = res
    return out


# --------------------------------------------------------------------------- B03
def b03(T):
    out = {"label": "B03 topology (EXPLORATORY; same model, P8 split)"}
    arms = sorted({r["arm"] for r in T})
    for split in ("dev", "eval", "all"):
        rows = [r for r in T if split == "all" or r["split"] == split]
        res = {}
        for a in arms:
            rs = [r for r in rows if r["arm"] == a and r["ok"] is not None]
            tok = [r["in"] + r["out"] for r in rs if r["in"] is not None]
            lat = [r["latency_ms"] for r in rs if r["latency_ms"] is not None]
            res[a] = {
                "accuracy": mean_ci(rs, lambda r: float(r["ok"])),
                "by_domain": {
                    d: mean_ci([r for r in rs if r["domain"] == d], lambda r: float(r["ok"]))["est"]
                    for d in ("math", "qa")
                },
                "calls": round(sum(r["calls"] for r in rs) / max(1, len(rs)), 3),
                "mean_tokens": round(sum(tok) / len(tok), 1) if tok else None,
                "mean_latency_ms": round(sum(lat) / len(lat), 1) if lat else None,
            }
        by = {a: [r for r in rows if r["arm"] == a] for a in arms}
        comps = {}
        for x, y, why in (
            ("t1_planner_executor", "t2_single_verifier", "2-call matched"),
            ("t3_b3", "b1_single_sc3", "3-call matched"),
            ("t3_b3", "t1_planner_executor", "effect of adding the verifier"),
            ("t2_single_verifier", "b0_single", "effect of adding a verifier to a single agent"),
            ("t1_planner_executor", "b0_single", "effect of plan/execute separation"),
            ("s0_strong_single", "b0_single", "strong vs plain single prompt"),
            ("t3_b3", "s0_strong_single", "B3 vs strong single"),
        ):
            if x in by and y in by:
                comps[f"{x} - {y}"] = {"why": why, **(paired_diff(by[x], by[y]) or {})}
        res["paired_differences"] = comps
        out[split] = res
    return out


# --------------------------------------------------------------------------- B04
def policy_eval(rows, choose, signal_calls=0):
    """choose(s) -> action name or 'stop'. Returns metrics over rows (complete-case)."""
    res_rows = []
    for s in rows:
        a = choose(s)
        if a == "stop":
            y, c, tok, lat = 0.0, 0, 0, 0.0
        else:
            y = float(s[f"y_{a}"])
            c = ACTIONS[a]
            cs = s.get(f"cost_{a}") if a != "keep" else None
            tok = 0 if cs is None else cs["in"] + cs["out"]
            lat = 0.0 if cs is None else cs["latency_ms"]
        res_rows.append(
            {
                "task_id": s["task_id"],
                "y": y,
                "k": float(s["y_keep"]),
                "c": c,
                "tok": tok,
                "lat": lat,
                "a": a,
            }
        )
    return {
        "success": mean_ci(res_rows, lambda r: r["y"]),
        "recovery_given_F_wrong": cluster_ratio(res_rows, lambda r: r["y"], lambda r: not r["k"]),
        "degradation_given_F_correct": cluster_ratio(
            res_rows, lambda r: 1 - r["y"], lambda r: bool(r["k"])
        ),
        "net_gain_vs_keep": mean_ci(res_rows, lambda r: r["y"] - r["k"]),
        "extra_calls": round(sum(r["c"] for r in res_rows) / len(res_rows) + signal_calls, 3),
        "extra_calls_excluding_signal": round(sum(r["c"] for r in res_rows) / len(res_rows), 3),
        "extra_tokens": round(sum(r["tok"] for r in res_rows) / len(res_rows), 1),
        "extra_latency_ms": round(sum(r["lat"] for r in res_rows) / len(res_rows), 1),
        "action_mix": dict(Counter(r["a"] for r in res_rows)),
    }


def b04(S, ML):
    out = {
        "label": "B04 budget-constrained selective recovery (EXPLORATORY; fit on dev, scored on eval)"
    }
    need = ["y_keep", "y_reverify", "y_retry", "y_replan"]
    st = [s for s in S if all(s[k] is not None for k in need)]
    out["complete_case_states"] = {"used": len(st), "total": len(S)}
    dev = [s for s in st if s["split"] == "dev"]
    ev = [s for s in st if s["split"] == "eval"]
    pr = (ML or {}).get("predictions_logreg", {})
    budgets = {}
    for Bud in (0, 1, 2, 3):
        feas = [a for a, c in ACTIONS.items() if c <= Bud]
        pol = {}
        pol["no_recovery"] = lambda s: "keep"
        for a in ("reverify", "retry", "replan"):
            if ACTIONS[a] <= Bud:
                pol[f"always_{a}"] = lambda s, a=a: a
        # best fixed action on dev (matched-compute resampling baseline)
        bf = max(feas, key=lambda a: (sum(s[f"y_{a}"] for s in dev), -ACTIONS[a]))
        pol["best_fixed_on_dev"] = lambda s, bf=bf: bf

        # confidence threshold on logprob P(final correct) and on prompted confidence
        def tune(sig):
            best = ("keep", 0.0, -1.0)
            vals = sorted({sig(s) for s in dev if sig(s) is not None})
            for a in feas:
                if a == "keep":
                    continue
                for t in vals + [1.01]:
                    v = sum(
                        (s[f"y_{a}"] if (sig(s) is not None and sig(s) < t) else s["y_keep"])
                        for s in dev
                    )
                    if v > best[2] or (v == best[2] and ACTIONS[a] < ACTIONS[best[0]]):
                        best = (a, t, v)
            return best

        for nm, sig in (
            ("confidence_logprob", lambda s: s["obs_p_final"]),
            (
                "confidence_prompted",
                lambda s: (
                    None if s["obs_det_confidence"] is None else s["obs_det_confidence"] / 100
                ),
            ),
        ):
            a, t, _ = tune(sig)
            pol[nm] = lambda s, a=a, t=t, sig=sig: (
                a if (sig(s) is not None and sig(s) < t) else "keep"
            )
            out.setdefault("tuned", {})[f"B{Bud}:{nm}"] = {"action": a, "tau": t}
        # risk-aware (logreg predicted success per action; dev OOF to tune delta)
        if pr:

            def pick(s, split, delta):
                p = pr["dev_oof" if split == "dev" else "eval"]
                pk = p["keep_success"].get(s["run_id"])
                best, gain = "keep", delta
                for a in feas:
                    if a == "keep":
                        continue
                    pa = p[f"{a}_success"].get(s["run_id"])
                    if pk is None or pa is None:
                        continue
                    if pa - pk > gain:
                        best, gain = a, pa - pk
                return best

            grid = [x / 100 for x in range(-10, 51, 2)]
            dbest = max(grid, key=lambda d: (sum(s[f"y_{pick(s, 'dev', d)}"] for s in dev), d))
            out.setdefault("tuned", {})[f"B{Bud}:risk_aware"] = {"delta": dbest}
            pol["risk_aware_logreg"] = ("risk", dbest)
        # random feasible (exact expectation over feasible non-stop actions)
        res = {}
        for split, rows in (("dev", dev), ("eval", ev)):
            r = {}
            for nm, f in pol.items():
                if isinstance(f, tuple):
                    d = f[1]
                    r[nm] = policy_eval(
                        rows, lambda s, d=d, split=split: pick(s, split, d), signal_calls=1
                    )
                else:
                    sc = (
                        1
                        if nm == "confidence_logprob"
                        else (1 if nm == "confidence_prompted" else 0)
                    )
                    r[nm] = policy_eval(rows, f, signal_calls=sc)
            # random: average of fixed-action policies
            fixed = [policy_eval(rows, lambda s, a=a: a) for a in feas]
            r["random_feasible"] = {
                "success_est": round(sum(x["success"]["est"] for x in fixed) / len(fixed), 4),
                "extra_calls": round(sum(ACTIONS[a] for a in feas) / len(feas), 3),
                "net_gain_vs_keep_est": round(
                    sum(x["net_gain_vs_keep"]["est"] for x in fixed) / len(fixed), 4
                ),
            }

            # oracle upper bound (single logged draws; optimistic)
            def orc(s):
                if s["y_keep"]:
                    return "keep"
                for a in sorted(feas, key=lambda a: ACTIONS[a]):
                    if s[f"y_{a}"]:
                        return a
                return "keep"

            r["oracle_upper_bound"] = policy_eval(rows, orc)
            res[split] = r
        budgets[f"B{Bud}"] = res
    out["budgets"] = budgets
    # Pareto frontier on eval: (extra calls incl. signal, success)
    pts = []
    for bk, v in budgets.items():
        for nm, m in v["eval"].items():
            if nm == "oracle_upper_bound":
                continue
            s = m["success"]["est"] if "success" in m else m["success_est"]
            pts.append({"budget": bk, "policy": nm, "extra_calls": m["extra_calls"], "success": s})
    front = [
        p
        for p in pts
        if not any(
            q["extra_calls"] <= p["extra_calls"]
            and q["success"] >= p["success"]
            and (q["extra_calls"] < p["extra_calls"] or q["success"] > p["success"])
            for q in pts
        )
    ]
    out["eval_points"] = pts
    out["eval_pareto_frontier"] = sorted(front, key=lambda p: p["extra_calls"])
    return out


# --------------------------------------------------------------------------- B06
def b06(S, P7):
    out = {"label": "B06 placebo robustness (EXPLORATORY)"}
    if P7 is not None:
        br = P7["branches"]
        prof = {}
        for loc, ctx in (("L1", "full"), ("L2", "full"), ("L1", "restricted")):
            for v in ("a", "b", "c"):
                rs = [
                    r
                    for r in br
                    if r["kind"] == "P0"
                    and r["loc"] == loc
                    and r["ctx"] == ctx
                    and r.get("variant") == v
                    and r["final_ok"] is not None
                    and r["id_ok"] is not None
                ]
                if not rs:
                    continue
                prof[f"P0{v}/{loc}/{ctx}"] = {
                    "flip_rate": cluster_ratio(
                        rs, lambda r: r["final_ok"] != r["id_ok"], lambda r: 1
                    ),
                    "signed_change_placebo_minus_identity": mean_ci(
                        rs, lambda r: float(r["final_ok"]) - float(r["id_ok"])
                    ),
                    "answer_text_change": cluster_ratio(
                        rs, lambda r: bool(r.get("changed")), lambda r: 1
                    ),
                }
        out["p7_placebo_profile_EXPLORATORY_P7_data"] = prof
        idr = {}
        for loc, ctx in (("L1", "full"), ("L2", "full"), ("L1", "restricted")):
            ids = [
                r
                for r in br
                if r["kind"] == "identity" and r["loc"] == loc and r["ctx"] == ctx
                and r["final_ok"] is not None and r.get("src_final_ok") is not None
            ]
            idr[f"{loc}/{ctx}"] = {
                "success_agreement": cluster_ratio(
                    ids, lambda r: r["final_ok"] == r["src_final_ok"], lambda r: 1
                ),
                "note": "restricted identity changes the executor's context, so it is not a "
                "replay of the source" if ctx == "restricted" else "seed-matched replay",
            }
        out["p7_identity_replay_vs_source_EXPLORATORY_P7_data"] = idr
        # Conclusion sensitivity: H1/H2 with each single placebo variant as the reference arm
        sens = {}
        for h, loc in (("H1", "L2"), ("H2", "L1")):
            for ref, var in (
                ("identity", None),
                ("P0a", ["a"]),
                ("P0b", ["b"]),
                ("P0c", ["c"]),
                ("P0abc", ["a", "b", "c"]),
            ):
                ps, _ = fault_pairs(
                    br,
                    kind="F2",
                    loc=loc,
                    ctx="full",
                    severities=["S1", "S2"],
                    reference="identity" if ref == "identity" else "placebo",
                    placebo_variants=var,
                )
                sm = summarize(ps, n_perm=20000, b=2000, seed=SEED)
                sens[f"{h}:ref={ref}"] = {
                    k: sm[k] for k in ("estimate", "ci95", "p_two_sided", "tasks")
                }
        out["p7_conclusion_sensitivity_to_reference_EXPLORATORY_P7_data"] = sens
    st = [s for s in S if s["y_keep"] is not None]
    p8 = {}
    for loc in ("L1", "L2"):
        idk = f"ctl_identity_{loc}"
        for v in ("p0a", "p0d"):
            k = f"ctl_{v}_{loc}"
            rs = [s for s in st if s[k] is not None and s[idk] is not None]
            p8[f"{v}/{loc}"] = {
                "n": len(rs),
                "applicable": sum(1 for s in st if s[k + "_status"] == "executable"),
                "flip_vs_identity": cluster_ratio(
                    rs, lambda s, k=k, idk=idk: s[k] != s[idk], lambda s: 1
                ),
                "signed_change_vs_identity": mean_ci(
                    rs, lambda s, k=k, idk=idk: float(s[k]) - float(s[idk])
                ),
                "answer_change_vs_identity": cluster_ratio(
                    rs, lambda s, k=k, idk=idk: s[k + "_final"] != s[idk + "_final"], lambda s: 1
                ),
            }
        rs = [s for s in st if s[idk] is not None]
        p8[f"identity_replay/{loc}"] = {
            "success_agreement_with_source": cluster_ratio(
                rs, lambda s, idk=idk: s[idk] == s["y_keep"], lambda s: 1
            ),
            "identical_final_with_source": cluster_ratio(
                rs, lambda s, idk=idk: s[idk + "_final"] == s["y_keep_final_answer"], lambda s: 1
            ),
        }
    out["p8_controls"] = p8
    out["json_serialization_placebo"] = (
        "not applicable: agents receive canonical JSON (AgentSpec.build_context -> canonical_json), "
        "so key order / indentation never reach the model"
    )
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", required=True)
    ap.add_argument("--ml", default=None)
    ap.add_argument("--p7", default=None)
    ap.add_argument("--p7-sources", default=None)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    R = json.loads(Path(a.records).read_text())
    ML = json.loads(Path(a.ml).read_text()) if a.ml and Path(a.ml).exists() else None
    P7 = json.loads(Path(a.p7).read_text()) if a.p7 and Path(a.p7).exists() else None
    if P7 is not None and a.p7_sources:
        from multiagentfailbench.config import load_experiment
        from multiagentfailbench.experiments.metrics import _success
        from multiagentfailbench.experiments.runner import effective_results

        e = load_experiment(Path(a.p7_sources))
        ok = {r.run_id: _success(r) for r in effective_results(e.namespace_dir)}
        for r in P7["branches"]:
            r["src_final_ok"] = ok.get(r["source"])
    S = R["states"]
    rep = {
        "label": R["label"],
        "b01": b01(S, P7),
        "b02": b02(S),
        "b03": b03(R["topology"]),
        "b04": b04(S, ML),
        "b06": b06(S, P7),
    }
    p = Path(a.out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rep, indent=1, sort_keys=True, default=str) + "\n")
    print("wrote", p)


if __name__ == "__main__":
    main()
