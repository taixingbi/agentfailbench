"""P10 analyses (EXPLORATORY): B03 heterogeneous verification, B05 recovery-signal feasibility,
B04 prompt 2x2, B06 selective-recovery pilot. Reads only result tables; no model calls.

    uv run --with scikit-learn python scripts/p10_analysis.py \
        --records results/tables/p10/p10_records.json --prompts results/tables/p10/p10_prompt_records.json \
        --out results/tables/p10/p10_analysis.json

Rules (docs/p10_protocol.md): thresholds, rules and models are fitted on `dev` only and scored on
`eval`; 95% CIs are task-cluster percentile bootstraps (B=2000, seed 20261216); ground truth is
used only to score outcomes, never as a policy input; agreement is never treated as correctness.
"""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SEED = 20261216
B = 2000


def ci_ratio(rows, num, den):
    by = defaultdict(lambda: [0.0, 0.0])
    for r in rows:
        d = den(r)
        if d:
            by[r["task_id"]][0] += float(num(r))
            by[r["task_id"]][1] += float(d)
    ts = sorted(by)
    n = sum(by[t][1] for t in ts)
    if not n:
        return {"est": None, "n": 0, "ci95": None}
    rng = random.Random(SEED)
    bs = []
    for _ in range(B):
        s = [ts[rng.randrange(len(ts))] for _ in ts]
        dn = sum(by[t][1] for t in s)
        if dn:
            bs.append(sum(by[t][0] for t in s) / dn)
    bs.sort()
    return {
        "est": round(sum(by[t][0] for t in ts) / n, 4),
        "n": round(n),
        "tasks": len(ts),
        "ci95": [
            round(bs[int(0.025 * (len(bs) - 1))], 4),
            round(bs[int(0.975 * (len(bs) - 1))], 4),
        ],
    }


def mean(rows, f):
    return ci_ratio(rows, f, lambda r: 1)


def auroc(y, s):
    y, s = np.asarray(y, float), np.asarray(s, float)
    m = ~np.isnan(s)
    y, s = y[m], s[m]
    if len(set(y.tolist())) < 2:
        return None
    return round(float(roc_auc_score(y, s)), 4)


def brier_ece(p, y, bins=10):
    pr = [(a, b) for a, b in zip(p, y, strict=True) if a is not None and b is not None]
    if not pr:
        return None
    br = sum((a - b) ** 2 for a, b in pr) / len(pr)
    ece = 0.0
    for i in range(bins):
        sel = [
            (a, b) for a, b in pr if i / bins <= a < (i + 1) / bins or (i == bins - 1 and a == 1)
        ]
        if sel:
            ece += (
                len(sel)
                / len(pr)
                * abs(sum(a for a, _ in sel) / len(sel) - sum(b for _, b in sel) / len(sel))
            )
    return {"n": len(pr), "brier": round(br, 4), "ece": round(ece, 4)}


def same(a, b):
    return a is not None and b is not None and a == b


# ----------------------------------------------------------------------------- B03
def verifier_block(rows, cand, fin, dec):
    rs = [r for r in rows if r[cand] is not None and r[fin] is not None]
    t = Counter(("C" if r[cand] else "I") + "->" + ("C" if r[fin] else "I") for r in rs)
    return {
        "n": len(rs),
        "transitions": dict(sorted(t.items())),
        "decisions": dict(Counter(r[dec] or "none" for r in rs)),
        "accuracy_final": mean(rs, lambda r: r[fin]),
        "accuracy_no_verifier": mean(rs, lambda r: r[cand]),
        "net_verifier_effect": mean(rs, lambda r: float(r[fin]) - float(r[cand])),
        "harmful_C_to_I": ci_ratio(rs, lambda r: not r[fin], lambda r: bool(r[cand])),
        "correction_I_to_C": ci_ratio(rs, lambda r: bool(r[fin]), lambda r: not r[cand]),
        "false_acceptance_wrong_among_accepted": ci_ratio(
            rs, lambda r: not r[cand], lambda r: r[dec] == "accept"
        ),
        "miss_accepted_among_wrong": ci_ratio(
            rs, lambda r: r[dec] == "accept", lambda r: not r[cand]
        ),
        "detection_auroc_flag": auroc(
            [1 - int(r[cand]) for r in rs], [int(r[dec] != "accept") for r in rs]
        ),
    }


def b03(H):
    out = {"label": "B03 heterogeneous verification (EXPLORATORY; P8 split)"}
    for sp in ("eval", "dev"):
        rows = [r for r in H if r["split"] == sp]
        res = {
            "M0_qwen_qwen": verifier_block(rows, "y_q_cand", "y_q_final_qv", "q_dec_qv"),
            "M2_qwen_mistralV": verifier_block(rows, "y_q_cand", "y_q_final_mv", "q_dec_mv"),
            "M1_mistral_mistral": verifier_block(rows, "y_m_cand", "y_m_final_mv", "m_dec_mv"),
            "M3_mistral_qwenV": verifier_block(rows, "y_m_cand", "y_m_final_qv", "m_dec_qv"),
            "independent_single_qwen": mean(
                [r for r in rows if r["y_ind_q"] is not None], lambda r: r["y_ind_q"]
            ),
            "independent_single_mistral": mean(
                [r for r in rows if r["y_ind_m"] is not None], lambda r: r["y_ind_m"]
            ),
        }
        # agreement: candidate-conditioned (cross verifier accepts) vs independent (key match)
        agr = {}
        for ex, other_ind, cross_dec in (("q", "ind_m", "q_dec_mv"), ("m", "ind_q", "m_dec_qv")):
            rs = [r for r in rows if r[f"y_{ex}_cand"] is not None]
            ycand = f"y_{ex}_cand"
            ind_agree = lambda r, ex=ex, o=other_ind: same(r[f"key_{ex}_cand"], r[f"key_{o}"])  # noqa: E731
            cc_agree = lambda r, d=cross_dec: r[d] == "accept"  # noqa: E731
            agr[f"{ex}_executor"] = {
                "base_rate_candidate_correct": mean(rs, lambda r, y=ycand: r[y]),
                "independent_agreement_rate": mean(rs, ind_agree),
                "P_correct_given_independent_agree": ci_ratio(
                    rs, lambda r, y=ycand: r[y], ind_agree
                ),
                "P_correct_given_independent_disagree": ci_ratio(
                    rs, lambda r, y=ycand: r[y], lambda r, f=ind_agree: not f(r)
                ),
                "candidate_conditioned_accept_rate": mean(rs, cc_agree),
                "P_correct_given_cross_accept": ci_ratio(rs, lambda r, y=ycand: r[y], cc_agree),
                "P_correct_given_cross_flag": ci_ratio(
                    rs, lambda r, y=ycand: r[y], lambda r, f=cc_agree: not f(r)
                ),
                # anchoring: wrong candidates accepted by cross verifier vs reproduced by independent solver
                "wrong_cand_accepted_by_cross_verifier": ci_ratio(
                    rs, cc_agree, lambda r, y=ycand: not r[y]
                ),
                "wrong_cand_reproduced_by_independent_solver": ci_ratio(
                    rs, ind_agree, lambda r, y=ycand: not r[y]
                ),
                "auroc_independent_agree_for_correct": auroc(
                    [int(r[ycand]) for r in rs], [int(ind_agree(r)) for r in rs]
                ),
                "auroc_cross_accept_for_correct": auroc(
                    [int(r[ycand]) for r in rs], [int(cc_agree(r)) for r in rs]
                ),
            }
        res["agreement"] = agr
        q = [r for r in rows if r["obs_p_cand"] is not None]
        res["calibration_qwen_logprob_p_cand"] = brier_ece(
            [r["obs_p_cand"] for r in q], [int(r["y_q_cand"]) for r in q]
        )

        def avg(k, f="in"):
            v = [r[k][f] + (r[k]["out"] if f == "in" else 0) for r in rows if r.get(k)]
            return round(sum(v) / len(v), 1) if v else None

        def avg_lat(k):
            v = [r[k]["lat"] for r in rows if r.get(k)]
            return round(sum(v) / len(v), 1) if v else None

        res["overhead_tokens_mean"] = {
            k: avg(k)
            for k in (
                "cost_q_chain",
                "cost_m_chain",
                "cost_q_mv",
                "cost_m_qv",
                "cost_ind_q",
                "cost_ind_m",
            )
        }
        res["overhead_latency_ms_mean"] = {
            k: avg_lat(k)
            for k in (
                "cost_q_chain",
                "cost_m_chain",
                "cost_q_mv",
                "cost_m_qv",
                "cost_ind_q",
                "cost_ind_m",
            )
        }
        out[sp] = res
    return out


# ----------------------------------------------------------------------------- B05
def b05(H):
    """Executor vs verifier answer selection on disagreement states (Qwen executor; Qwen and
    Mistral verifiers). Labels from ground truth offline only."""
    out = {"label": "B05 recovery-signal feasibility (EXPLORATORY)"}
    for vname, fin, keyf, dec in (
        ("qwen_verifier", "y_q_final_qv", "key_q_final_qv", "q_dec_qv"),
        ("mistral_verifier", "y_q_final_mv", "key_q_final_mv", "q_dec_mv"),
    ):
        res = {}
        for sp in ("dev", "eval"):
            rows = [
                r
                for r in H
                if r["split"] == sp and r[fin] is not None and r["y_q_cand"] is not None
            ]
            dis = [r for r in rows if not same(r["key_q_cand"], r[keyf])]
            cls = Counter(
                ("exec_correct" if r["y_q_cand"] else "exec_wrong")
                + "/"
                + ("ver_correct" if r[fin] else "ver_wrong")
                for r in dis
            )
            # candidate selection rules on disagreement states
            rules = {
                "always_executor": lambda r: "e",
                "always_verifier": lambda r: "v",
                "indep_mistral_agree": lambda r: (
                    "v"
                    if same(r[keyf], r["key_ind_m"]) and not same(r["key_q_cand"], r["key_ind_m"])
                    else "e"
                ),
                "indep_qwen_agree": lambda r: (
                    "v"
                    if same(r[keyf], r["key_ind_q"]) and not same(r["key_q_cand"], r["key_ind_q"])
                    else "e"
                ),
                "logprob_final_ge_cand": lambda r: (
                    "v" if (r["obs_p_final"] or 0) >= (r["obs_p_cand"] or 0) else "e"
                ),
            }
            sel = {}
            for n, f in rules.items():
                sel[n] = mean(dis, lambda r, f=f: r[fin] if f(r) == "v" else r["y_q_cand"])
            sel["oracle"] = mean(dis, lambda r: max(int(r[fin]), int(r["y_q_cand"])))
            # discrimination among one-correct disagreement states: target = verifier correct
            one = [r for r in dis if bool(r[fin]) != bool(r["y_q_cand"])]
            tgt = [int(r[fin]) for r in one]
            sig = {
                "indep_mistral_agrees_with_verifier_minus_executor": [
                    int(same(r[keyf], r["key_ind_m"])) - int(same(r["key_q_cand"], r["key_ind_m"]))
                    for r in one
                ],
                "indep_qwen_agrees_with_verifier_minus_executor": [
                    int(same(r[keyf], r["key_ind_q"])) - int(same(r["key_q_cand"], r["key_ind_q"]))
                    for r in one
                ],
                "logprob_p_final_minus_p_cand": [
                    np.nan
                    if r["obs_p_final"] is None or r["obs_p_cand"] is None
                    else r["obs_p_final"] - r["obs_p_cand"]
                    for r in one
                ],
                "neg_det_confidence": [
                    np.nan if r["obs_det_confidence"] is None else -r["obs_det_confidence"]
                    for r in one
                ],
            }
            res[sp] = {
                "states": len(rows),
                "disagreement_states": len(dis),
                "disagreement_rate": mean(rows, lambda r: not same(r["key_q_cand"], r[keyf])),
                "classification": dict(cls),
                "one_correct_states": len(one),
                "auroc_for_verifier_correct": {k: auroc(tgt, v) for k, v in sig.items()},
                "selection_accuracy_on_disagreement": sel,
                "selection_minus_always_executor": {
                    n: mean(
                        dis,
                        lambda r, f=f: (r[fin] if f(r) == "v" else r["y_q_cand"]) - r["y_q_cand"],
                    )
                    for n, f in rules.items()
                    if n != "always_executor"
                },
            }
        # feasibility rule: a non-trivial rule beats always-executor on dev with CI excluding 0
        inf = [
            n
            for n, m in res["dev"]["selection_minus_always_executor"].items()
            if n != "always_verifier" and m["ci95"] and m["ci95"][0] > 0
        ]
        res["informative_rules_dev"] = inf
        out[vname] = res
    return out


# ----------------------------------------------------------------------------- B04
def b04(P):
    if not P:
        return {"label": "B04 prompts: no data"}
    out = {"label": "B04 strengthened prompts 2x2 (EXPLORATORY; prompts frozen on dev)"}
    for sp in sorted({r["split"] for r in P}):
        arms = defaultdict(list)
        for r in P:
            if r["split"] == sp:
                arms[r["arm"]].append(r)
        res = {}
        for a, rs in sorted(arms.items()):
            b3 = rs[0]["cand_ok"] is not None or a.startswith("b3")
            res[a] = {
                "n": len(rs),
                "accuracy": mean([r for r in rs if r["ok"] is not None], lambda r: r["ok"]),
                "accuracy_no_verifier": mean(
                    [r for r in rs if r.get("cand_ok") is not None], lambda r: r["cand_ok"]
                )
                if b3
                else None,
                "verifier_effect": mean(
                    [r for r in rs if r.get("cand_ok") is not None],
                    lambda r: float(r["ok"] or 0) - float(r["cand_ok"]),
                )
                if b3
                else None,
                "harmful_C_to_I": ci_ratio(
                    [r for r in rs if r.get("cand_ok") is not None],
                    lambda r: not r["ok"],
                    lambda r: bool(r["cand_ok"]),
                )
                if b3
                else None,
                "correction_I_to_C": ci_ratio(
                    [r for r in rs if r.get("cand_ok") is not None],
                    lambda r: bool(r["ok"]),
                    lambda r: not r["cand_ok"],
                )
                if b3
                else None,
                "decisions": dict(Counter(r.get("decision") or "none" for r in rs)),
                "invalid_or_rejected": sum(1 for r in rs if r["term"] != "completed"),
                "mean_tokens": round(sum(r["tok"] for r in rs) / len(rs), 1),
            }

        # paired differences vs original (same task, rep)
        def paired(a, b, fa="ok", fb="ok"):
            A = {(r["task_id"], r["rep"]): r for r in arms.get(a, [])}
            Bm = {(r["task_id"], r["rep"]): r for r in arms.get(b, [])}
            rows = [
                {"task_id": k[0], "d": float(A[k][fa] or 0) - float(Bm[k][fb] or 0)}
                for k in A
                if k in Bm and A[k][fa] is not None and Bm[k][fb] is not None
            ]
            return mean(rows, lambda r: r["d"]) if rows else None

        res["paired"] = {
            f"{a} - b3_original": paired(a, "b3_original") for a in arms if a != "b3_original"
        }
        out[sp] = res
    return out


# ----------------------------------------------------------------------------- B06
def b06(R):
    if not R:
        return {"label": "B06 pilot: no data"}
    need = (
        "y_cand",
        "y_final",
        "y_reverify",
        "y_retry",
        "y_replan",
        "y_ind_m",
        "y_ind_q",
        "y_mv_final",
    )
    st = [r for r in R if all(r[k] is not None for k in need)]
    out = {
        "label": "B06 selective-recovery pilot (EXPLORATORY; fit on dev, scored on eval)",
        "complete_case_states": {"used": len(st), "total": len(R)},
    }
    dev = [r for r in st if r["split"] == "dev"]
    ev = [r for r in st if r["split"] == "eval"]
    if not dev or not ev:
        out["note"] = "pilot data incomplete; policies not evaluated"
        return out

    # features available per budget (extra calls relative to planner+executor)
    def feats(r, level):
        f = [
            int(r["domain"] == "math"),
            r["obs_cand_reasoning_chars"] / 1000,
            r["obs_cand_intermediate_n"],
        ]
        if level == -1:  # post-hoc ablation: no verifier; executor vs same-model resample only
            return f + [int(same(r["key_cand"], r["key_ind_q"]))]
        if level >= 1:  # Qwen verifier called
            f += [
                int(r["obs_decision"] == "accept"),
                r["obs_answer_changed"],
                r["obs_verifier_rationale_chars"] / 1000,
                r["obs_final_in_cand_intermediate"],
            ]
        if level >= 2:  # + independent solves (same-model Qwen resample; Mistral)
            f += [
                int(same(r["key_cand"], r["key_ind_q"])),
                int(same(r["key_final"], r["key_ind_q"])),
                int(same(r["key_cand"], r["key_ind_m"])),
                int(same(r["key_final"], r["key_ind_m"])),
            ]
        if level >= 3:  # + logprob scores (2 short calls) -> counted as 1 extra for budget 3 cap
            f += [r["obs_p_cand"] or 0.0, r["obs_p_final"] or 0.0]
        return f

    def lr_fit(rows, level, target):
        X = np.array([feats(r, level) for r in rows], float)
        y = np.array([target(r) for r in rows], int)
        if len(set(y.tolist())) < 2:
            return lambda r: float(y.mean())
        m = make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000)).fit(X, y)
        return lambda r, m=m, level=level: float(
            m.predict_proba(np.array([feats(r, level)], float))[0, 1]
        )

    def evalp(rows, choose):
        res = []
        for r in rows:
            ans, cost = choose(r)
            res.append(
                {"task_id": r["task_id"], "y": float(ans), "c": cost, "k": float(r["y_cand"])}
            )
        return {
            "success": mean(res, lambda x: x["y"]),
            "minus_no_verifier": mean(res, lambda x: x["y"] - x["k"]),
            "degradation_given_exec_correct": ci_ratio(
                res, lambda x: 1 - x["y"], lambda x: bool(x["k"])
            ),
            "recovery_given_exec_wrong": ci_ratio(res, lambda x: x["y"], lambda x: not x["k"]),
            "extra_calls": round(sum(x["c"] for x in res) / len(res), 3),
        }

    pol = {}

    def pick_by(r, ref):  # choose the answer (exec or verifier) the reference supports; tie -> exec
        if same(r["key_final"], r[ref]) and not same(r["key_cand"], r[ref]):
            return r["y_final"]
        return r["y_cand"]

    def learned(level, opts, cost):
        fits = {o: lr_fit(dev, level, lambda r, o=o: r[o]) for o in opts}

        def f(r):
            sc = {o: fits[o](r) for o in opts}
            b = max(sc, key=lambda o: (sc[o], o == "y_cand"))
            return (r[b], cost)

        return f

    # B0 (2-call planner+executor system)
    pol["B0:no_verifier_KEEP_EXECUTOR"] = lambda r: (r["y_cand"], 0)
    # B1
    pol["B1:always_ACCEPT_VERIFIER"] = lambda r: (r["y_final"], 1)
    pol["B1:REVERT_TO_EXECUTOR(always; same answer as B0)"] = lambda r: (r["y_cand"], 1)
    pol["B1:mistral_verifier_only"] = lambda r: (r["y_mv_final"], 1)
    pol["B1:mistral_independent_only"] = lambda r: (r["y_ind_m"], 1)
    pol["B1:qwen_independent_resample_only"] = lambda r: (r["y_ind_q"], 1)
    pol["B1:learned_select_exec_vs_verifier"] = learned(1, ("y_cand", "y_final"), 1)
    # B2: verifier + one independent solve, or a 2-call recovery action
    pol["B2:disagreement_select_by_qwen_resample"] = lambda r: (pick_by(r, "key_ind_q"), 2)
    pol["B2:disagreement_select_by_mistral_independent"] = lambda r: (pick_by(r, "key_ind_m"), 2)
    pol["B2:learned_select_exec_verifier_qwen_resample"] = learned(
        2, ("y_cand", "y_final", "y_ind_q"), 2
    )
    pol["B2:always_RETRY_EXECUTOR"] = lambda r: (r["y_retry"], 2)
    pol["B2:REVERIFY(second verifier draw if first changed answer)"] = lambda r: (
        r["y_final"] if same(r["key_final"], r["key_cand"]) else r["y_reverify"],
        2,
    )
    # B3: verifier + two independent solves / logprob scores / REPLAN / majority
    pol["B3:learned_select_exec_verifier_qwen_resample_mistral"] = learned(
        2, ("y_cand", "y_final", "y_ind_q", "y_ind_m"), 3
    )
    pol["B3:confidence_select_logprob(verifier+2 scores)"] = lambda r: (
        (r["y_final"] if (r["obs_p_final"] or 0) > (r["obs_p_cand"] or 0) else r["y_cand"]),
        3,
    )
    pol["B3:always_REPLAN"] = lambda r: (r["y_replan"], 3)
    pol["B3:majority(exec,verifier,qwen_resample,retry)"] = lambda r: (_majority(r), 3)
    # POST-HOC ABLATION (added after eval results were seen; excluded from best-policy selection):
    # isolates the verifier's contribution by selecting between executor and resample only.
    pol["B1:ablation_learned_select_exec_vs_qwen_resample(no verifier)"] = learned(
        -1, ("y_cand", "y_ind_q"), 1
    )
    # oracle (offline upper bound) per budget
    pol["B1:oracle(exec|verifier)"] = lambda r: (max(r["y_cand"], r["y_final"]), 1)
    pol["B2:oracle(exec|verifier|qwen_resample)"] = lambda r: (
        max(r["y_cand"], r["y_final"], r["y_ind_q"]),
        2,
    )
    pol["B3:oracle(exec|verifier|qwen_resample|mistral)"] = lambda r: (
        max(r["y_cand"], r["y_final"], r["y_ind_q"], r["y_ind_m"]),
        3,
    )
    res = {}
    for sp, rows in (("dev", dev), ("eval", ev)):
        res[sp] = {n: evalp(rows, f) for n, f in pol.items()}
        res[sp]["B1:random_exec_or_verifier(expected)"] = {
            "success": mean(rows, lambda r: (r["y_cand"] + r["y_final"]) / 2),
            "minus_no_verifier": mean(rows, lambda r: (r["y_final"] - r["y_cand"]) / 2),
            "extra_calls": 1,
        }
    out["policies"] = res
    best = {}
    for b in ("B1", "B2", "B3"):
        cands = {
            n: m
            for n, m in res["eval"].items()
            if n.startswith(b) and "oracle" not in n and "random" not in n and "ablation" not in n
        }
        dev_best = max(cands, key=lambda n: res["dev"][n]["success"]["est"])
        best[b] = {"chosen_on_dev": dev_best, "eval": res["eval"][dev_best]}
    out["best_non_oracle_chosen_on_dev"] = best
    out["main_question"] = (
        "Does any non-oracle policy (chosen on dev) beat no verifier (KEEP_EXECUTOR) on eval? "
        "See best_non_oracle_chosen_on_dev[*].eval.minus_no_verifier (CI excluding 0 => yes)."
    )
    return out


def _majority(r):
    ks = [
        (r["key_cand"], r["y_cand"]),
        (r["key_final"], r["y_final"]),
        (r["key_ind_q"], r["y_ind_q"]),
        (r["key_retry_final"], r["y_retry"]),
    ]
    cnt = Counter(k for k, _ in ks if k is not None)
    if not cnt:
        return r["y_cand"]
    top, n = cnt.most_common(1)[0]
    if n == 1:
        return r["y_cand"]
    return next(y for k, y in ks if k == top)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", required=True)
    ap.add_argument("--prompts", default=None)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    R = json.loads(Path(a.records).read_text())
    P = (
        json.loads(Path(a.prompts).read_text())["rows"]
        if a.prompts and Path(a.prompts).exists()
        else []
    )
    out = {"label": R["label"]}
    if R["hetero"]:
        out["b03"] = b03(R["hetero"])
        out["b05"] = b05(R["hetero"])
    out["b04"] = b04(P)
    out["b06"] = b06(R["pilot"])
    Path(a.out).write_text(json.dumps(out, indent=1, sort_keys=True, default=str) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
