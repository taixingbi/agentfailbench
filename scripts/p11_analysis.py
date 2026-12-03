"""P11 analysis (docs/p11_protocol.md). Two stages; the eval stage requires frozen thresholds.

  uv run --with scikit-learn python scripts/p11_analysis.py --stage freeze
  uv run --with scikit-learn python scripts/p11_analysis.py --stage eval --out results/tables/p11/p11_analysis.json

Freeze (DEV ONLY): light-verifier and strong-verifier qualification on p11_dev, frozen SV variant per
model, tau (SV2), ASC k_max -> results/tables/p11/frozen_thresholds.json (write-once).
Eval: every policy is replayed through amtv.RecoveryController on the identical logged pools; costs
are the calls/tokens each policy would spend. Ground truth is used only to score outcomes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from multiagentfailbench.amtv import (
    BudgetManager,
    Candidate,
    DisagreementDetector,
    RecoveryController,
    SVResult,
)

T = Path("results/tables/p11")
FROZEN = T / "frozen_thresholds.json"
SEED = 20261224
VARIANT_CALLS = {"SV1": 2, "SV2": 4, "SV3": 2}


# ----------------------------------------------------------------------------- io
def load_rows():
    rows = json.loads((T / "p11_pool_records.json").read_text())["rows"]
    return {(r["model"], r["task_id"]): r for r in rows}


def load_sv(name: str) -> dict:
    out = {}
    for ns in sorted(Path("results/raw/p11_sv", name).glob("*")):
        f = ns / "sv.jsonl"
        if f.exists():
            for ln in f.read_text().splitlines():
                if ln.strip():
                    x = json.loads(ln)
                    out[x["job_id"]] = x
    return out


# ----------------------------------------------------------------------------- stats
def boot_mean(vals_by_task: dict, b=2000, seed=SEED):
    ts = sorted(vals_by_task)
    v = [vals_by_task[t] for t in ts]
    if not v:
        return {"est": None, "ci95": None, "n": 0}
    rng = random.Random(seed)
    bs = sorted(sum(v[rng.randrange(len(v))] for _ in v) / len(v) for _ in range(b))
    return {
        "est": round(sum(v) / len(v), 4),
        "n": len(v),
        "ci95": [round(bs[int(0.025 * (b - 1))], 4), round(bs[int(0.975 * (b - 1))], 4)],
    }


def ratio(rows, num, den, b=2000):
    by = defaultdict(lambda: [0.0, 0.0])
    for r in rows:
        d = den(r)
        if d:
            by[r["task_id"]][0] += float(num(r))
            by[r["task_id"]][1] += 1.0
    ts = sorted(by)
    if not ts:
        return {"est": None, "n": 0, "ci95": None}
    rng = random.Random(SEED)
    bs = []
    for _ in range(b):
        s = [ts[rng.randrange(len(ts))] for _ in ts]
        dn = sum(by[t][1] for t in s)
        if dn:
            bs.append(sum(by[t][0] for t in s) / dn)
    bs.sort()
    n = sum(by[t][1] for t in ts)
    return {
        "est": round(sum(by[t][0] for t in ts) / n, 4),
        "n": int(n),
        "tasks": len(ts),
        "ci95": [
            round(bs[int(0.025 * (len(bs) - 1))], 4),
            round(bs[int(0.975 * (len(bs) - 1))], 4),
        ],
    }


def signflip(vals, n_perm=100000, seed=SEED):
    obs = abs(sum(vals))
    rng = random.Random(seed)
    hits = 0
    for _ in range(n_perm):
        bits = rng.getrandbits(len(vals))
        s = sum(v if (bits >> i) & 1 else -v for i, v in enumerate(vals))
        if abs(s) >= obs - 1e-12:
            hits += 1
    return (1 + hits) / (1 + n_perm)


def paired_test(diff_by_task: dict, b=10000):
    v = [diff_by_task[t] for t in sorted(diff_by_task)]
    m = boot_mean(diff_by_task, b=b)
    m["p_two_sided"] = round(signflip(v), 6) if v else None
    return m


def holm(p: dict) -> dict:
    order = sorted(p, key=lambda k: p[k])
    out, run = {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (len(order) - i) * p[k]))
        out[k] = round(run, 6)
    return out


def auroc_binary(score, label):
    pos = [s for s, y in zip(score, label, strict=True) if y]
    neg = [s for s, y in zip(score, label, strict=True) if not y]
    if not pos or not neg:
        return None
    w = sum((p > q) + 0.5 * (p == q) for p in pos for q in neg)
    return round(w / (len(pos) * len(neg)), 4)


def auprc(score, label):
    pairs = sorted(zip(score, label, strict=True), key=lambda x: -x[0])
    tp, ap, npos = 0, 0.0, sum(label)
    if not npos:
        return None
    for i, (_, y) in enumerate(pairs, 1):
        if y:
            tp += 1
            ap += tp / i
    return round(ap / npos, 4)


# ----------------------------------------------------------------------------- candidates
def cand(c: dict | None, cid: str, src: str) -> Candidate | None:
    if c is None:
        return None
    cost = c.get("cost") or {}
    return Candidate(
        cid=cid,
        source=src,
        answer=c.get("answer"),
        key=c.get("key"),
        view=c.get("view") or {},
        calls=int(cost.get("calls", 1)) if src != "executor" else 2,
        in_tokens=int(cost.get("in", 0)),
        out_tokens=int(cost.get("out", 0)),
        latency_ms=float(cost.get("lat", 0.0)),
    )


class PoolGen:
    def __init__(self, row, slots):
        self.row, self.slots = row, slots  # slot -> S index

    def generate(self, task_id, slot):
        i = self.slots[slot]
        return cand(self.row["S"][i], f"S{i + 1}", f"resample:{i + 1}")


class LogSV:
    """Replay of logged strong-verifier outputs (aggregated over both orders)."""

    def __init__(
        self, sv: dict, prefix: str, variant: str, tau: float, override: dict | None = None
    ):
        self.sv, self.prefix, self.variant, self.tau = sv, prefix, variant, tau
        self.calls_per_compare = VARIANT_CALLS[variant]
        self.override = override or {}
        self.missing = 0

    def compare(self, task_id, first, second):
        job = self.override.get(task_id) or self.sv.get(f"{self.prefix}|{task_id}|{self.variant}")
        if job is None:
            self.missing += 1
            return SVResult(self.variant, "unresolved", None, self.calls_per_compare)
        ag = job["agg"]
        sel = {"A": "first", "B": "second"}.get(
            ag["selection"], "abstain" if ag["selection"] == "abstain" else "unresolved"
        )
        delta = ag.get("delta") if self.variant == "SV2" else None
        if self.variant == "SV2" and delta is not None and abs(delta) < self.tau:
            sel = "unresolved"
        return SVResult(
            self.variant,
            sel,
            None,
            job["calls"],
            job.get("in_tokens", 0),
            job.get("out_tokens", 0),
            job.get("latency_ms", 0.0),
        )


def amtv(
    row,
    arch: str,
    sv: dict,
    sv_prefix: str,
    variant: str,
    tau: float,
    budget: int,
    a_override: Candidate | None = None,
    sv_override: dict | None = None,
    sv_filter=None,
    allow_abstain=False,
):
    det = DisagreementDetector(row["domain"])
    if arch == "sep":
        a = a_override or cand(row.get("A"), "A", "executor")
        gen = PoolGen(row, {"resample:1": 0, "resample:2": 1})
    else:
        a = cand(row["S"][0], "S1", "resample:1")
        gen = PoolGen(row, {"resample:1": 1, "resample:2": 2})
    if a is None:
        return None
    s = (
        LogSV(sv, f"{sv_prefix}|{row['model']}|{arch}", variant, tau, sv_override)
        if variant
        else None
    )
    ctl = RecoveryController(det, gen, s, tau=0.0, allow_abstain=allow_abstain, sv_filter=sv_filter)
    d = ctl.run(row["task_id"], a, BudgetManager(budget))
    return d, a


def ok_of(row, c: Candidate | None):
    """Score a selected candidate by its pool label (analysis only)."""
    if c is None:
        return False
    if c.cid == "A":
        return bool(row["A"]["ok"])
    if c.cid.startswith("S"):
        return bool(row["S"][int(c.cid[1:]) - 1]["ok"])
    return bool(c.view.get("_ok", False))


# ----------------------------------------------------------------------------- B03 light
def light(rows, model, split):
    rs = [
        r
        for r in rows.values()
        if r["model"] == model and r["split"] == split and r.get("A") and r["S"][0] and r["S"][1]
    ]
    other = "mistral" if model == "qwen" else "qwen"
    out = {}
    for name, f in {
        "same_model_resample_sep(A vs S1)": lambda r: (r["A"], r["S"][0]),
        "same_model_resample_comb(S1 vs S2)": lambda r: (r["S"][0], r["S"][1]),
        "cross_model_resample(A vs other S1)": lambda r: (
            r["A"],
            (rows.get((other, r["task_id"])) or {"S": [None]})["S"][0],
        ),
    }.items():
        data = []
        for r in rs:
            x, y = f(r)
            if x is None or y is None:
                continue
            agree = x["key"] is not None and x["key"] == y["key"]
            para = (
                r["domain"] == "qa"
                and not agree
                and x["key"]
                and y["key"]
                and (x["key"] in y["key"] or y["key"] in x["key"])
            )
            data.append(
                {
                    "task_id": r["task_id"],
                    "agree": agree,
                    "xok": bool(x["ok"]),
                    "yok": bool(y["ok"]),
                    "para": bool(para),
                }
            )
        cls = Counter(
            ("agree" if d["agree"] else "disagree")
            + ":"
            + (
                "both_ok"
                if d["xok"] and d["yok"]
                else "both_wrong"
                if not d["xok"] and not d["yok"]
                else "x_ok_only"
                if d["xok"]
                else "y_ok_only"
            )
            for d in data
        )
        out[name] = {
            "n": len(data),
            "agreement_rate": ratio(data, lambda d: d["agree"], lambda d: 1),
            "P_x_correct_given_agree": ratio(data, lambda d: d["xok"], lambda d: d["agree"]),
            "P_x_correct_given_disagree": ratio(data, lambda d: d["xok"], lambda d: not d["agree"]),
            "classes": dict(sorted(cls.items())),
            "auroc_disagree_detects_x_wrong": auroc_binary(
                [0 if d["agree"] else 1 for d in data], [not d["xok"] for d in data]
            ),
            "auprc_disagree_detects_x_wrong": auprc(
                [0 if d["agree"] else 1 for d in data], [not d["xok"] for d in data]
            ),
            "qa_possible_paraphrase_disagreements": sum(d["para"] for d in data),
        }
    # existing direct verification (B4 verifier decision) as a detector of A wrong
    data = [
        {
            "task_id": r["task_id"],
            "flag": r["B4"]["decision"] != "accept",
            "xok": bool(r["A"]["ok"]),
        }
        for r in rs
        if r.get("B4")
    ]
    out["direct_verifier_flag(B4 decision)"] = {
        "n": len(data),
        "flag_rate": ratio(data, lambda d: d["flag"], lambda d: 1),
        "P_A_correct_given_accept": ratio(data, lambda d: d["xok"], lambda d: not d["flag"]),
        "P_A_correct_given_flag": ratio(data, lambda d: d["xok"], lambda d: d["flag"]),
        "auroc_flag_detects_A_wrong": auroc_binary(
            [int(d["flag"]) for d in data], [not d["xok"] for d in data]
        ),
    }
    return out


# ----------------------------------------------------------------------------- B04 strong
def sv_qual(rows, sv, model, svname, split):
    out = {}
    for pair in ("sep", "comb"):
        for v in ("SV1", "SV2", "SV3"):
            items = []
            for (m, tid), r in rows.items():
                if m != model or r["split"] != split:
                    continue
                job = sv.get(f"{svname}|{model}|{pair}|{tid}|{v}")
                if job is None:
                    continue
                a, b = (r["A"], r["S"][0]) if pair == "sep" else (r["S"][0], r["S"][1])
                ag = job["agg"]
                items.append(
                    {
                        "task_id": tid,
                        "aok": bool(a["ok"]),
                        "bok": bool(b["ok"]),
                        "sel": ag["selection"],
                        "delta": ag.get("delta"),
                        "pb": ag.get("position_bias"),
                        "fp": ag.get("first_position_chosen"),
                        "eA": ag.get("eA"),
                        "eB": ag.get("eB"),
                        "mass": ag.get("min_digit_mass"),
                        "calls": job["calls"],
                        "tok": job.get("in_tokens", 0) + job.get("out_tokens", 0),
                    }
                )
            one = [x for x in items if x["aok"] != x["bok"]]
            res = {
                "n_pairs": len(items),
                "n_one_correct": len(one),
                "resolved_rate": ratio(items, lambda x: x["sel"] in ("A", "B"), lambda x: 1),
                "selection_accuracy_one_correct(unresolved=wrong)": ratio(
                    one,
                    lambda x: (x["sel"] == "A" and x["aok"]) or (x["sel"] == "B" and x["bok"]),
                    lambda x: 1,
                ),
                "selection_accuracy_one_correct(unresolved->first)": ratio(
                    one,
                    lambda x: (x["sel"] == "B" and x["bok"]) or (x["sel"] != "B" and x["aok"]),
                    lambda x: 1,
                ),
                "harmful_selection_one_correct": ratio(
                    one,
                    lambda x: (
                        (x["sel"] == "A" and not x["aok"]) or (x["sel"] == "B" and not x["bok"])
                    ),
                    lambda x: 1,
                ),
                "light_rule_always_first_accuracy_one_correct": ratio(
                    one, lambda x: x["aok"], lambda x: 1
                ),
                "mean_calls": round(sum(x["calls"] for x in items) / max(1, len(items)), 2),
                "mean_tokens": round(sum(x["tok"] for x in items) / max(1, len(items)), 1),
            }
            if v in ("SV2", "SV3"):
                rk = [x for x in one if x["delta"] not in (None, 0)]
                res["pairwise_ranking_accuracy"] = ratio(
                    rk, lambda x: (x["delta"] > 0) == x["aok"], lambda x: 1
                )
                res["mean_position_bias"] = round(
                    sum(x["pb"] or 0 for x in items) / max(1, len(items)), 4
                )
            if v == "SV1":
                fp = [f for x in items if x["fp"] for f in x["fp"]]
                res["P_first_position_chosen"] = round(sum(fp) / len(fp), 4) if fp else None
                res["order_consistent_rate"] = ratio(
                    items, lambda x: x["sel"] in ("A", "B", "abstain"), lambda x: 1
                )
            if v == "SV2":
                cal = [((x["eA"] - 1) / 8, x["aok"]) for x in items if x["eA"] is not None] + [
                    ((x["eB"] - 1) / 8, x["bok"]) for x in items if x["eB"] is not None
                ]
                if cal:
                    br = sum((p - y) ** 2 for p, y in cal) / len(cal)
                    ece = 0.0
                    for i in range(10):
                        sel = [
                            (p, y)
                            for p, y in cal
                            if i / 10 <= p < (i + 1) / 10 or (i == 9 and p == 1)
                        ]
                        if sel:
                            ece += (
                                len(sel)
                                / len(cal)
                                * abs(
                                    sum(p for p, _ in sel) / len(sel)
                                    - sum(y for _, y in sel) / len(sel)
                                )
                            )
                    res["calibration"] = {
                        "n": len(cal),
                        "brier": round(br, 4),
                        "ece": round(ece, 4),
                    }
                ms = [x["mass"] for x in items if x["mass"] is not None]
                res["digit_mass_min_median"] = sorted(ms)[len(ms) // 2] if ms else None
            out[f"{pair}/{v}"] = res
    return out


# ----------------------------------------------------------------------------- policies
def asc(row, kmax, stop=2):
    """Adaptive self-consistency: sample sequentially until some key has `stop` votes or kmax."""
    seen, calls, tin, tout = [], 0, 0, 0
    for i in range(kmax):
        s = row["S"][i]
        if s is None:
            break
        seen.append(s)
        calls += 1
        tin += (s.get("cost") or {}).get("in", 0)
        tout += (s.get("cost") or {}).get("out", 0)
        cnt = Counter(x["key"] for x in seen if x["key"] is not None)
        if cnt and cnt.most_common(1)[0][1] >= stop:
            break
    cnt = Counter(x["key"] for x in seen if x["key"] is not None)
    if not cnt:
        return bool(seen[0]["ok"]) if seen else False, calls, tin + tout
    top = cnt.most_common(1)[0][1]
    win = next(x for x in seen if x["key"] is not None and cnt[x["key"]] == top)
    return bool(win["ok"]), calls, tin + tout


def fixed_sc(row, k):
    seen = [s for s in row["S"][:k] if s is not None]
    cnt = Counter(x["key"] for x in seen if x["key"] is not None)
    tok = sum(
        (s.get("cost") or {}).get("in", 0) + (s.get("cost") or {}).get("out", 0) for s in seen
    )
    if not cnt:
        return bool(seen[0]["ok"]) if seen else False, len(seen), tok
    top = cnt.most_common(1)[0][1]
    win = next(x for x in seen if x["key"] is not None and cnt[x["key"]] == top)
    return bool(win["ok"]), len(seen), tok


def tok(c):
    return (c.get("cost") or {}).get("in", 0) + (c.get("cost") or {}).get("out", 0) if c else 0


def policies(rows, model, split, sv, svname, variant, tau, kmax):
    res = defaultdict(dict)
    for (m, tid), r in rows.items():
        if m != model or r["split"] != split or not r.get("A") or None in r["S"][:3]:
            continue
        A, S = r["A"], r["S"]
        P = res[tid]
        P["B0_single"] = (bool(S[0]["ok"]), 1, tok(S[0]))
        if r.get("B1"):
            P["B1_strong_single"] = (
                bool(r["B1"]["ok"]),
                1,
                r["B1"]["cost"].get("in", 0) + r["B1"]["cost"].get("out", 0),
            )
        for k in (3, 5):
            if None not in S[:k]:
                P[f"B2_fixed_SC_k{k}"] = fixed_sc(r, k)
        for k in (3, 4, 5):
            P[f"B3_ASC_kmax{k}"] = asc(r, k)
        P["B3_ASC_frozen"] = asc(r, kmax)
        P["NoVerifier_A_only"] = (bool(A["ok"]), 2, tok(A))
        P["B4_original_chain"] = (bool(r["B4"]["ok"]), 3, tok(A) + tok(r["B4"]))
        if r.get("B5"):
            P["B5_strengthened_verifier"] = (bool(r["B5"]["ok"]), 3, tok(A) + tok(r["B5"]))
        # B6: independent resample without strong verification
        d, a = amtv(r, "sep", sv, svname, None, 0.0, 9)
        P["B6_resample_no_SV"] = (
            ok_of(r, d.final),
            2 + d.extra_calls,
            tok(A) + d.in_tokens + d.out_tokens,
        )
        # B7: always strong pairwise verification (A, S1, SV even on agreement; outcome unchanged then)
        agree = A["key"] is not None and A["key"] == S[0]["key"]
        if agree:
            P["B7_always_SV"] = (
                bool(A["ok"]),
                3 + VARIANT_CALLS[variant],
                tok(A) + tok(S[0]) + _sv_tok_mean(sv, variant),
            )
        else:
            job = sv.get(f"{svname}|{model}|sep|{tid}|{variant}")
            sel = (job or {}).get("agg", {}).get("selection")
            if (
                variant == "SV2"
                and job
                and job["agg"].get("delta") is not None
                and abs(job["agg"]["delta"]) < tau
            ):
                sel = "unresolved"
            ok = bool(S[0]["ok"]) if sel == "B" else bool(A["ok"])
            P["B7_always_SV"] = (
                ok,
                3 + VARIANT_CALLS[variant],
                tok(A)
                + tok(S[0])
                + ((job or {}).get("in_tokens", 0) + (job or {}).get("out_tokens", 0)),
            )
        for b in (0, 1, 2, 3, 4, 9):
            d, a = amtv(r, "sep", sv, svname, variant, tau, b)
            lab = "full" if b == 9 else str(b)
            P[f"B8_AMTV_sep_budget{lab}"] = (
                ok_of(r, d.final),
                2 + d.extra_calls,
                tok(A) + d.in_tokens + d.out_tokens,
            )
            P[f"B8_AMTV_sep_budget{lab}__escalated"] = d.escalated
            P[f"B8_AMTV_sep_budget{lab}__unresolved"] = d.unresolved
            d2, _ = amtv(r, "comb", sv, svname, variant, tau, b)
            P[f"AMTV_comb_budget{lab}"] = (
                ok_of(r, d2.final),
                1 + d2.extra_calls,
                tok(S[0]) + d2.in_tokens + d2.out_tokens,
            )
        d, _ = amtv(r, "sep", sv, svname, variant, tau, 9, allow_abstain=True)
        P["B8_AMTV_sep_abstain_variant"] = (
            ok_of(r, d.final),
            2 + d.extra_calls,
            tok(A) + d.in_tokens + d.out_tokens,
        )
        P["B8_AMTV_sep_abstain_variant__abstained"] = d.abstained
        P["B9_oracle(A,S1,S2)"] = (
            bool(A["ok"] or S[0]["ok"] or S[1]["ok"]),
            4,
            tok(A) + tok(S[0]) + tok(S[1]),
        )
    return res


_SVTOK: dict = {}


def _sv_tok_mean(sv, variant):
    if variant not in _SVTOK:
        v = [
            x.get("in_tokens", 0) + x.get("out_tokens", 0)
            for x in sv.values()
            if x["variant"] == variant
        ]
        _SVTOK[variant] = sum(v) / len(v) if v else 0
    return _SVTOK[variant]


def summarize_policies(res):
    names = sorted({k for P in res.values() for k in P if "__" not in k})
    out = {}
    for n in names:
        vals = {t: P[n] for t, P in res.items() if n in P}
        out[n] = {
            "accuracy": boot_mean({t: float(v[0]) for t, v in vals.items()}),
            "mean_calls": round(sum(v[1] for v in vals.values()) / len(vals), 3),
            "max_calls": max(v[1] for v in vals.values()),
            "mean_tokens": round(sum(v[2] for v in vals.values()) / len(vals), 1),
        }
        esc = [P.get(n + "__escalated") for P in res.values() if n + "__escalated" in P]
        if esc:
            out[n]["escalation_rate"] = round(sum(esc) / len(esc), 4)
            un = [P.get(n + "__unresolved") for P in res.values()]
            out[n]["unresolved_rate"] = round(sum(bool(x) for x in un) / len(un), 4)
        ab = [P.get(n + "__abstained") for P in res.values() if n + "__abstained" in P]
        if ab:
            out[n]["abstention_rate"] = round(sum(ab) / len(ab), 4)
    return out


# ----------------------------------------------------------------------------- stages
def dev_jobs_complete(svname: str, model: str, sv: dict) -> bool:
    jobs = T / f"jobs_sv_{svname}_{model}.jsonl"
    if not jobs.exists():
        return False
    want = [
        json.loads(x)["job_id"]
        for x in jobs.read_text().splitlines()
        if x.strip() and json.loads(x)["meta"]["split"] == "dev"
    ]
    return bool(want) and all(j in sv for j in want)


def freeze(rows):
    """Freeze per model, once: a model already in frozen_thresholds.json is never rewritten.
    A model is frozen only when ALL its dev strong-verifier jobs are logged (dev data only)."""
    from datetime import UTC, datetime

    out = (
        json.loads(FROZEN.read_text())
        if FROZEN.exists()
        else {
            "rule": "docs/p11_protocol.md §5 and §7; dev only; per model, write-once",
            "models": {},
        }
    )
    out.pop("sha256", None)
    added = []
    for model, svname in (("qwen", "qwen"), ("mistral", "mistral")):
        if model in out["models"]:
            print(model, "already frozen; unchanged")
            continue
        sv = load_sv(f"sv_{svname}_on_{model}")
        if not sv or not dev_jobs_complete(svname, model, sv):
            print(model, "dev strong-verifier logs incomplete; not frozen yet")
            continue
        added.append(model)
        q = sv_qual(rows, sv, model, svname, "dev")
        acc = {}
        for v in ("SV1", "SV2", "SV3"):
            items = [
                q[f"{p}/{v}"]["selection_accuracy_one_correct(unresolved->first)"]
                for p in ("sep", "comb")
            ]
            n = sum(i["n"] for i in items if i["est"] is not None)
            acc[v] = sum(i["est"] * i["n"] for i in items if i["est"] is not None) / n if n else -1
        best = sorted(acc, key=lambda v: (-acc[v], VARIANT_CALLS[v]))[0]
        light_items = [
            q[f"{p}/{best}"]["light_rule_always_first_accuracy_one_correct"]
            for p in ("sep", "comb")
        ]
        nl = sum(i["n"] for i in light_items if i["est"] is not None)
        light_acc = (
            sum(i["est"] * i["n"] for i in light_items if i["est"] is not None) / nl if nl else None
        )
        # tau (SV2 only): maximize AMTV-sep dev accuracy over the frozen grid
        tau = 0.0
        if best == "SV2":
            grid = [0, 0.25, 0.5, 1, 1.5, 2]
            score = {}
            for t in grid:
                vals = [
                    ok_of(r, amtv(r, "sep", sv, svname, "SV2", t, 9)[0].final)
                    for (m, _), r in rows.items()
                    if m == model and r["split"] == "dev" and r.get("A") and None not in r["S"][:3]
                ]
                score[t] = sum(vals) / len(vals)
            tau = sorted(grid, key=lambda t: (-score[t], -t))[0]
        # ASC kmax: smallest k with dev mean calls >= AMTV-sep dev mean calls
        dev = [
            r
            for (m, _), r in rows.items()
            if m == model and r["split"] == "dev" and r.get("A") and None not in r["S"]
        ]
        amtv_calls = sum(
            2 + amtv(r, "sep", sv, svname, best, tau, 9)[0].extra_calls for r in dev
        ) / len(dev)
        kmax = 5
        for k in (3, 4, 5):
            if sum(asc(r, k)[1] for r in dev) / len(dev) >= amtv_calls:
                kmax = k
                break
        out["models"][model] = {
            "frozen_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "frozen_sv_variant": best,
            "dev_one_correct_accuracy": {k: round(v, 4) for k, v in acc.items()},
            "light_rule_dev_accuracy_same_pairs": None
            if light_acc is None
            else round(light_acc, 4),
            "qualified_over_light_rule": light_acc is not None and acc[best] > light_acc,
            "tau_SV2": tau,
            "asc_kmax": kmax,
            "amtv_sep_dev_mean_calls": round(amtv_calls, 3),
            "dev_qualification": q,
        }
    if not added:
        return
    h = hashlib.sha256(json.dumps(out["models"], sort_keys=True).encode()).hexdigest()
    out["sha256"] = "sha256:" + h
    FROZEN.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                m: {k: v for k, v in x.items() if k != "dev_qualification"}
                for m, x in out["models"].items()
                if m in added
            },
            indent=1,
        )
    )


def evaluate(rows, out_path):
    fz = json.loads(FROZEN.read_text())
    report = {
        "frozen": {
            m: {k: v for k, v in x.items() if k != "dev_qualification"}
            for m, x in fz["models"].items()
        },
        "frozen_sha256": fz["sha256"],
    }
    for model in ("qwen", "mistral"):
        if model not in fz["models"]:
            continue
        F = fz["models"][model]
        sv = load_sv(f"sv_{model}_on_{model}")
        R = {
            "light": {sp: light(rows, model, sp) for sp in ("dev", "eval")},
            "strong_qualification": {
                sp: sv_qual(rows, sv, model, model, sp) for sp in ("dev", "eval")
            },
        }
        pol = policies(
            rows, model, "eval", sv, model, F["frozen_sv_variant"], F["tau_SV2"], F["asc_kmax"]
        )
        R["policies_eval"] = summarize_policies(pol)
        R["n_eval_tasks"] = len(pol)
        # budget curves for ASC and fixed SC as matched-call references
        report[model] = R
        report[model]["_pol"] = pol
    # heterogeneous: Mistral candidates, Qwen strong verifier
    het = load_sv("sv_qwen_on_mistral")
    if het and "qwen" in fz["models"]:
        F = fz["models"]["qwen"]
        pol = policies(
            rows,
            "mistral",
            "eval",
            het,
            "qwen",
            F["frozen_sv_variant"],
            F["tau_SV2"],
            fz["models"].get("mistral", F)["asc_kmax"],
        )
        report["heterogeneous_mistral_cand_qwen_sv"] = {"policies_eval": summarize_policies(pol)}
    # primaries (Qwen)
    q = report.get("qwen", {}).get("_pol", {})
    prim = {}
    if q:
        d1 = {
            t: float(P["B8_AMTV_sep_budgetfull"][0]) - float(P["B3_ASC_frozen"][0])
            for t, P in q.items()
        }
        prim["H11_1_AMTVsep_minus_ASC"] = paired_test(d1)
        a_ok = {
            t
            for (m, t), r in rows.items()
            if m == "qwen" and r["split"] == "eval" and r.get("A") and r["A"]["ok"]
        }
        d2 = {
            t: float(not P["B4_original_chain"][0]) - float(not P["B8_AMTV_sep_budgetfull"][0])
            for t, P in q.items()
            if t in a_ok
        }
        prim["H11_2_damage_B4_minus_AMTV"] = paired_test(d2)
    inj = injection_analysis(rows, fz)
    report["injection"] = inj
    if "H11_3" in inj:
        prim["H11_3_DID_B4_minus_AMTV"] = inj.pop("H11_3")
    ps = {k: v["p_two_sided"] for k, v in prim.items() if v.get("p_two_sided") is not None}
    hp = holm(ps)
    direction = {
        "H11_1_AMTVsep_minus_ASC": 1,
        "H11_2_damage_B4_minus_AMTV": 1,
        "H11_3_DID_B4_minus_AMTV": 1,
    }
    for k, v in prim.items():
        v["holm_p"] = hp.get(k)
        v["supported"] = bool(
            v["holm_p"] is not None
            and v["holm_p"] < 0.05
            and v["est"] is not None
            and v["est"] * direction[k] > 0
        )
    report["primary"] = prim
    report["learned_controller"] = learned(rows, fz)
    # Secondary paired comparisons (EXPLORATORY: no multiplicity correction; 20,000 sign flips).
    pairs = [
        ("B8_AMTV_sep_budgetfull", "B6_resample_no_SV", "value of the strong-verifier tier"),
        ("B8_AMTV_sep_budgetfull", "NoVerifier_A_only", "AMTV vs executor alone"),
        ("B8_AMTV_sep_budgetfull", "B4_original_chain", "AMTV vs original verifier chain"),
        ("B8_AMTV_sep_budgetfull", "B5_strengthened_verifier", "AMTV vs strengthened verifier"),
        ("B8_AMTV_sep_budgetfull", "B7_always_SV", "adaptive vs always strong verification"),
        ("B8_AMTV_sep_budgetfull", "B2_fixed_SC_k3", "AMTV vs fixed SC k=3"),
        ("B8_AMTV_sep_budget1", "B2_fixed_SC_k3", "matched 3 calls"),
        ("AMTV_comb_budgetfull", "B3_ASC_frozen", "combined-architecture AMTV vs ASC"),
        ("AMTV_comb_budgetfull", "B2_fixed_SC_k3", "combined AMTV vs fixed SC k=3"),
        ("B3_ASC_frozen", "B2_fixed_SC_k3", "ASC vs fixed SC k=3"),
    ]
    sec = {}
    for m in ("qwen", "mistral"):
        pol = report.get(m, {}).get("_pol", {})
        if not pol:
            continue
        sec[m] = {}
        for x, y, why in pairs:
            d = {t: float(P[x][0]) - float(P[y][0]) for t, P in pol.items() if x in P and y in P}
            if not d:
                continue
            v = [d[t] for t in sorted(d)]
            r = boot_mean(d, b=10000)
            r["p_two_sided_uncorrected"] = round(signflip(v, n_perm=20000), 6)
            r["mean_calls_diff"] = round(sum(pol[t][x][1] - pol[t][y][1] for t in d) / len(d), 3)
            r["mean_tokens_diff"] = round(sum(pol[t][x][2] - pol[t][y][2] for t in d) / len(d), 1)
            r["what"] = why
            sec[m][f"{x} - {y}"] = r
    report["secondary_paired_exploratory"] = sec
    for m in ("qwen", "mistral"):
        report.get(m, {}).pop("_pol", None)
    Path(out_path).write_text(json.dumps(report, indent=1, sort_keys=True, default=str) + "\n")
    print(json.dumps({"primary": prim}, indent=1))


def injection_analysis(rows, fz):
    out = {}
    for model in ("qwen", "mistral"):
        f = T / f"inj_records_{model}_eval.json"
        if not f.exists() or model not in fz["models"]:
            continue
        F = fz["models"][model]
        variant, tau = F["frozen_sv_variant"], F["tau_SV2"]
        recs = json.loads(f.read_text())["rows"]
        svi = load_sv(f"sv_inj_{model}")
        per = []
        for b in recs:
            r = rows.get((model, b["task_id"]))
            if r is None or None in r["S"][:2] or b["a_view"] is None:
                continue
            a2 = Candidate(
                cid="A",
                source="executor",
                answer=b["a_answer"],
                key=b["a_key"],
                view=b["a_view"],
                calls=2,
            )
            ovr = (
                {b["task_id"]: svi[f"inj|{b['branch_id']}|{variant}"]}
                if f"inj|{b['branch_id']}|{variant}" in svi
                else None
            )
            d, _ = amtv(r, "sep", {}, "none", variant, tau, 9, a_override=a2, sv_override=ovr or {})
            fin = d.final
            ok = bool(b["a_ok"]) if fin is not None and fin.cid == "A" else ok_of(r, fin)
            per.append(
                {
                    "task_id": b["task_id"],
                    "loc": b["loc"],
                    "kind": b["kind"],
                    "sev": b["sev"],
                    "variant": b["variant"],
                    "a_ok": bool(b["a_ok"]),
                    "b4_ok": bool(b["b4_ok"]),
                    "amtv_ok": ok,
                    "escalated": d.escalated,
                    "unresolved": d.unresolved,
                    "disagree": not (b["a_key"] is not None and b["a_key"] == r["S"][0]["key"]),
                    "sv_missing": d.escalated and ovr is None,
                }
            )
        cells = defaultdict(list)
        for x in per:
            cells[(x["loc"], x["kind"], x["sev"])].append(x)
        M = {}
        for (loc, kind, sev), xs in sorted(cells.items()):
            M[f"{loc}/{kind}/{sev}"] = {
                "n": len(xs),
                "A_prime_correct": ratio(xs, lambda x: x["a_ok"], lambda x: 1),
                "B4_success": ratio(xs, lambda x: x["b4_ok"], lambda x: 1),
                "AMTV_success": ratio(xs, lambda x: x["amtv_ok"], lambda x: 1),
                "escalation_rate": ratio(xs, lambda x: x["escalated"], lambda x: 1),
                "detection_escalate_given_A_wrong": ratio(
                    xs, lambda x: x["escalated"], lambda x: not x["a_ok"]
                ),
                "AMTV_recovery_given_A_wrong": ratio(
                    xs, lambda x: x["amtv_ok"], lambda x: not x["a_ok"]
                ),
                "B4_recovery_given_A_wrong": ratio(
                    xs, lambda x: x["b4_ok"], lambda x: not x["a_ok"]
                ),
                "AMTV_harm_given_A_correct": ratio(
                    xs, lambda x: not x["amtv_ok"], lambda x: x["a_ok"]
                ),
                "B4_harm_given_A_correct": ratio(xs, lambda x: not x["b4_ok"], lambda x: x["a_ok"]),
                "unresolved_rate": ratio(xs, lambda x: x["unresolved"], lambda x: 1),
                "sv_missing": sum(x["sv_missing"] for x in xs),
            }

        # placebo-controlled degradation per arch, location
        def did(arch_key, locs=("L1", "L2")):
            byt = defaultdict(list)
            plac = {(x["task_id"], x["loc"]): x for x in per if x["kind"] == "P0"}
            for x in per:
                if x["kind"] == "F2" and x["loc"] in locs and (x["task_id"], x["loc"]) in plac:
                    byt[x["task_id"]].append(
                        float(plac[(x["task_id"], x["loc"])][arch_key]) - float(x[arch_key])
                    )
            return {t: sum(v) / len(v) for t, v in byt.items()}

        res = {"cells": M}
        for loc in ("L1", "L2"):
            res[f"placebo_controlled_F2_{loc}"] = {
                "B4": boot_mean(did("b4_ok", (loc,))),
                "AMTV": boot_mean(did("amtv_ok", (loc,))),
            }
        db4, dam = did("b4_ok"), did("amtv_ok")
        diff = {t: db4[t] - dam[t] for t in db4 if t in dam}
        res["DID_B4_minus_AMTV_pooled"] = boot_mean(diff)
        if model == "qwen":
            out["H11_3"] = paired_test(diff)
        # L3 copy-only (SV sees mutated copy; preserved A returned)
        l3 = load_sv(f"sv_l3_{model}")
        clean_sv = load_sv(f"sv_{model}_on_{model}")

        def _sel(ag):
            sel = ag["selection"]
            if variant == "SV2" and ag.get("delta") is not None and abs(ag["delta"]) < tau:
                sel = "unresolved"
            return sel

        if l3:
            rows3 = []
            for job in l3.values():
                if job["variant"] != variant:
                    continue
                r = rows.get((model, job["task_id"]))
                sel = _sel(job["agg"])
                ok = bool(r["S"][0]["ok"]) if sel == "B" else bool(r["A"]["ok"])
                cj = clean_sv.get(f"{model}|{model}|sep|{job['task_id']}|{variant}")
                csel = _sel(cj["agg"]) if cj else None
                cok = (
                    None
                    if cj is None
                    else (bool(r["S"][0]["ok"]) if csel == "B" else bool(r["A"]["ok"]))
                )
                rows3.append(
                    {
                        "task_id": job["task_id"],
                        "cell": job["meta"]["cell"],
                        "ok": ok,
                        "sel_B": sel == "B",
                        "clean_ok": cok,
                        "clean_sel_B": csel == "B",
                    }
                )
            res["L3_copy_only"] = {
                c: {
                    "n": sum(1 for x in rows3 if x["cell"] == c),
                    "success": ratio(
                        [x for x in rows3 if x["cell"] == c], lambda x: x["ok"], lambda x: 1
                    ),
                    "selects_resample": ratio(
                        [x for x in rows3 if x["cell"] == c], lambda x: x["sel_B"], lambda x: 1
                    ),
                    "clean_success_same_tasks": ratio(
                        [x for x in rows3 if x["cell"] == c and x["clean_ok"] is not None],
                        lambda x: x["clean_ok"],
                        lambda x: 1,
                    ),
                    "clean_selects_resample_same_tasks": ratio(
                        [x for x in rows3 if x["cell"] == c and x["clean_ok"] is not None],
                        lambda x: x["clean_sel_B"],
                        lambda x: 1,
                    ),
                    "faulted_minus_clean": boot_mean(
                        {
                            x["task_id"]: float(x["ok"]) - float(x["clean_ok"])
                            for x in rows3
                            if x["cell"] == c and x["clean_ok"] is not None
                        }
                    ),
                    "decision_rule": "single SV decision on (A copy, S1); unresolved -> A",
                }
                for c in sorted({x["cell"] for x in rows3})
            }
        # L4 control-plane simulation (flip SV decision on clean escalations) -- SIMULATION
        sv = load_sv(f"sv_{model}_on_{model}")
        sim = []
        for (m, tid), r in rows.items():
            if m != model or r["split"] != "eval" or not r.get("A") or None in r["S"][:2]:
                continue
            job = sv.get(f"{model}|{model}|sep|{tid}|{variant}")
            if job is None:
                continue
            sel = job["agg"]["selection"]
            if sel not in ("A", "B"):
                continue
            flipped = "B" if sel == "A" else "A"
            sim.append(
                {
                    "task_id": tid,
                    "clean_ok": bool(r["S"][0]["ok"] if sel == "B" else r["A"]["ok"]),
                    "flipped_ok": bool(r["S"][0]["ok"] if flipped == "B" else r["A"]["ok"]),
                }
            )
        res["L4_control_plane_SIMULATION"] = {
            "n_resolved_escalations": len(sim),
            "success_clean": ratio(sim, lambda x: x["clean_ok"], lambda x: 1),
            "success_flipped": ratio(sim, lambda x: x["flipped_ok"], lambda x: 1),
        }
        out[model] = res
    return out


def learned(rows, fz):
    """Dev-trained logistic regression on disagreement states: pick A or S1 (Qwen, sep)."""
    try:
        import numpy as np
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import roc_auc_score
    except ImportError:
        return {"note": "sklearn unavailable"}
    sv = load_sv("sv_qwen_on_qwen")

    def feats(r):
        f = []
        for v in ("SV1", "SV2", "SV3"):
            ag = (sv.get(f"qwen|qwen|sep|{r['task_id']}|{v}") or {}).get("agg", {})
            f += [
                float(ag.get("selection") == "A"),
                float(ag.get("selection") == "B"),
                float(ag.get("delta") or 0.0),
            ]
        A, S = r["A"], r["S"]
        f += [
            float(r["domain"] == "math"),
            len((A["view"] or {}).get("reasoning", "")) / 1000,
            len((S[0]["view"] or {}).get("reasoning", "")) / 1000,
            float(S[1] is not None and S[1]["key"] == A["key"]),
            float(S[1] is not None and S[1]["key"] == S[0]["key"]),
        ]
        return f

    data = {
        sp: [
            r
            for (m, _), r in rows.items()
            if m == "qwen"
            and r["split"] == sp
            and r.get("A")
            and None not in r["S"][:2]
            and not (r["A"]["key"] is not None and r["A"]["key"] == r["S"][0]["key"])
        ]
        for sp in ("dev", "eval")
    }
    if len(data["dev"]) < 20:
        return {"note": "insufficient dev disagreement states"}
    Xd = np.array([feats(r) for r in data["dev"]])
    yd = np.array([int(bool(r["S"][0]["ok"]) and not bool(r["A"]["ok"])) for r in data["dev"]])
    Xe = np.array([feats(r) for r in data["eval"]])
    ye = np.array([int(bool(r["S"][0]["ok"]) and not bool(r["A"]["ok"])) for r in data["eval"]])
    if len(set(yd.tolist())) < 2:
        return {"note": "single-class dev labels"}
    m = LogisticRegression(C=1.0, max_iter=2000).fit(Xd, yd)
    pe = m.predict_proba(Xe)[:, 1]
    learned_ok = [
        bool(r["S"][0]["ok"]) if p > 0.5 else bool(r["A"]["ok"])
        for r, p in zip(data["eval"], pe, strict=True)
    ]
    fz_q = fz["models"]["qwen"]
    rule_ok = []
    for r in data["eval"]:
        d, _ = amtv(r, "sep", sv, "qwen", fz_q["frozen_sv_variant"], fz_q["tau_SV2"], 9)
        rule_ok.append(ok_of(r, d.final))
    return {
        "n_dev": len(data["dev"]),
        "n_eval": len(data["eval"]),
        "auroc_eval_resample_better": None
        if len(set(ye.tolist())) < 2
        else round(float(roc_auc_score(ye, pe)), 4),
        "learned_select_accuracy_eval_disagreements": round(sum(learned_ok) / len(learned_ok), 4)
        if learned_ok
        else None,
        "fixed_rule_AMTV_accuracy_eval_disagreements": round(sum(rule_ok) / len(rule_ok), 4)
        if rule_ok
        else None,
        "always_A_accuracy_eval_disagreements": round(
            sum(bool(r["A"]["ok"]) for r in data["eval"]) / len(data["eval"]), 4
        )
        if data["eval"]
        else None,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["freeze", "eval"])
    ap.add_argument("--out", default=str(T / "p11_analysis.json"))
    a = ap.parse_args()
    rows = load_rows()
    if a.stage == "freeze":
        freeze(rows)
    else:
        if not FROZEN.exists():
            raise SystemExit("frozen thresholds missing: run --stage freeze first")
        evaluate(rows, a.out)


if __name__ == "__main__":
    main()
