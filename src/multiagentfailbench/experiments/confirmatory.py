"""Pre-registered confirmatory analysis (P6, `docs/p6_preregistration.md` §6–§9).

Input: per-branch records as written by `scripts/p5_analysis.py` (`branches` list). The fields
used are kind, loc, ctx, sev, variant, source, task_id, domain, rep, final_ok, id_ok, cand_ok,
decision, propagation and solvable. Never reads references, traces or model outputs, and never
calls a model.

Conventions (frozen in the analysis plan, `data/manifests/main_study_v1_analysis_plan.json`):
- Every contrast is a **paired difference within a source run** (same task, repetition, location
  and context), oriented so that a positive value means "the reference arm succeeded more often".
- Pairs are averaged **within task first**, and the task means are the analysis units (equal task
  weights). This handles clustering by repetition, severity and applicability.
- Test: two-sided sign-flip permutation test on the task means (Monte Carlo, fixed seed).
  CI: percentile bootstrap over tasks (fixed seed).
- The placebo arm of a source is the mean success over its scored placebo variants at that
  location and context. Fault-vs-placebo is a direct paired contrast. Placebo *disagreement* rates
  are never subtracted from anything.
"""

from __future__ import annotations

import math
import random
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

ANALYSIS_VERSION = "p6-analysis-v1"


@dataclass(frozen=True)
class Pair:
    task_id: str
    domain: str
    source: str
    severity: str
    value: float


# --------------------------------------------------------------------------- arms
def _scored(r: dict) -> bool:
    return r.get("final_ok") is not None


def _arm_index(records: Iterable[dict]) -> dict[tuple, list[dict]]:
    idx: dict[tuple, list[dict]] = defaultdict(list)
    for r in records:
        idx[(r["source"], r["kind"], r["loc"], r["ctx"])].append(r)
    return idx


def _mean_success(rs: Sequence[dict], variants: Sequence[str] | None = None) -> float | None:
    vals = [
        float(bool(r["final_ok"]))
        for r in rs
        if _scored(r) and (variants is None or r.get("variant") in variants)
    ]
    return sum(vals) / len(vals) if vals else None


def reference_arm(
    idx: dict, source: str, loc: str, ctx: str, reference: str, variants: Sequence[str] | None
) -> float | None:
    if reference == "identity":
        return _mean_success(idx.get((source, "identity", loc, ctx), []))
    if reference == "placebo":
        return _mean_success(idx.get((source, "P0", loc, ctx), []), variants)
    raise ValueError(f"unknown reference arm {reference!r}")


# --------------------------------------------------------------------------- pair builders
def fault_pairs(
    records: Sequence[dict],
    *,
    kind: str,
    loc: str,
    ctx: str,
    severities: Sequence[str],
    reference: str,
    placebo_variants: Sequence[str] | None = None,
    unscored_fault_as: float | None = None,
    domains: Sequence[str] | None = None,
    clean_qualified_only: bool = False,
) -> tuple[list[Pair], Counter]:
    """`reference − fault` per executed fault branch; returns pairs and a missingness count."""
    idx = _arm_index(records)
    pairs: list[Pair] = []
    miss: Counter = Counter()
    for r in records:
        if (r["kind"], r["loc"], r["ctx"]) != (kind, loc, ctx) or r["sev"] not in severities:
            continue
        if domains is not None and r["domain"] not in domains:
            continue
        miss["fault_branches"] += 1
        if clean_qualified_only and not r.get("id_ok"):
            miss["excluded_not_clean_qualified"] += 1
            continue
        ref = reference_arm(idx, r["source"], loc, ctx, reference, placebo_variants)
        if ref is None:
            miss["missing_reference_arm"] += 1
            continue
        if _scored(r):
            f = float(bool(r["final_ok"]))
        elif unscored_fault_as is not None:
            f = unscored_fault_as
            miss["unscored_fault_imputed"] += 1
        else:
            miss["unscored_fault_excluded"] += 1
            continue
        pairs.append(Pair(r["task_id"], r["domain"], r["source"], r["sev"], ref - f))
    return pairs, miss


def placebo_vs_identity_pairs(
    records: Sequence[dict], *, loc: str, ctx: str, placebo_variants: Sequence[str] | None = None
) -> tuple[list[Pair], Counter]:
    """`identity − placebo arm` per source (the clean-vs-placebo contrast)."""
    idx = _arm_index(records)
    meta = {r["source"]: r for r in records}
    pairs, miss = [], Counter()
    for src in sorted({s for (s, k, lo, c) in idx if k == "identity" and lo == loc and c == ctx}):
        i = reference_arm(idx, src, loc, ctx, "identity", None)
        p = reference_arm(idx, src, loc, ctx, "placebo", placebo_variants)
        miss["sources"] += 1
        if i is None or p is None:
            miss["missing_arm"] += 1
            continue
        m = meta[src]
        pairs.append(Pair(m["task_id"], m["domain"], src, "S0", i - p))
    return pairs, miss


def restriction_cost_pairs(records: Sequence[dict]) -> tuple[list[Pair], Counter]:
    """Clean restriction-induced degradation: identity(L1 full) − identity(L1 restricted)."""
    idx = _arm_index(records)
    meta = {r["source"]: r for r in records}
    pairs, miss = [], Counter()
    for src in sorted({s for (s, k, lo, c) in idx if k == "identity" and lo == "L1"}):
        a = reference_arm(idx, src, "L1", "full", "identity", None)
        b = reference_arm(idx, src, "L1", "restricted", "identity", None)
        miss["sources"] += 1
        if a is None or b is None:
            miss["missing_arm"] += 1
            continue
        m = meta[src]
        pairs.append(Pair(m["task_id"], m["domain"], src, "S0", a - b))
    return pairs, miss


def interaction_pairs(
    records: Sequence[dict],
    *,
    severities: Sequence[str],
    reference: str,
    placebo_variants: Sequence[str] | None = None,
    solvable_only: bool = False,
) -> tuple[list[Pair], Counter]:
    """F1 at L1: (ref_R − F1_R) − (ref_F − F1_F) per source × severity applicable in both contexts.

    Positive = injection-induced degradation is larger under restricted context. Restriction-induced
    degradation itself (ref_F − ref_R) is reported separately by `restriction_cost_pairs`.
    """
    idx = _arm_index(records)
    f1: dict[tuple, dict] = {}
    for r in records:
        if r["kind"] == "F1" and r["loc"] == "L1" and r["sev"] in severities:
            f1[(r["source"], r["sev"], r["ctx"])] = r
    pairs, miss = [], Counter()
    for (src, sev, ctx), r_full in sorted(f1.items()):
        if ctx != "full":
            continue
        r_res = f1.get((src, sev, "restricted"))
        miss["full_branches"] += 1
        if r_res is None:
            miss["not_applicable_in_both_contexts"] += 1
            continue
        if solvable_only and not r_res.get("solvable"):
            miss["excluded_not_solvable"] += 1
            continue
        refs = [
            reference_arm(idx, src, "L1", c, reference, placebo_variants)
            for c in ("full", "restricted")
        ]
        if None in refs or not (_scored(r_full) and _scored(r_res)):
            miss["missing_arm_or_unscored"] += 1
            continue
        d_full = refs[0] - float(bool(r_full["final_ok"]))
        d_res = refs[1] - float(bool(r_res["final_ok"]))
        pairs.append(Pair(r_full["task_id"], r_full["domain"], src, sev, d_res - d_full))
    return pairs, miss


# --------------------------------------------------------------------------- inference
def task_means(pairs: Iterable[Pair]) -> dict[str, float]:
    per: dict[str, list[float]] = defaultdict(list)
    for p in pairs:
        per[p.task_id].append(p.value)
    return {t: sum(v) / len(v) for t, v in sorted(per.items())}


def sign_flip_p(values: Sequence[float], n_perm: int, seed: int) -> float:
    """Two-sided Monte Carlo sign-flip p-value for mean(values) = 0; (1 + hits) / (1 + n_perm)."""
    n = len(values)
    if n == 0:
        return float("nan")
    obs = abs(sum(values))
    rng = random.Random(seed)
    hits = 0
    tol = 1e-12
    for _ in range(n_perm):
        bits = rng.getrandbits(n)
        s = 0.0
        for i, v in enumerate(values):
            s += v if (bits >> i) & 1 else -v
        if abs(s) >= obs - tol:
            hits += 1
    return (1 + hits) / (1 + n_perm)


def bootstrap_ci(
    values: Sequence[float], b: int, seed: int, level: float = 0.95
) -> tuple[float, float]:
    n = len(values)
    if n == 0:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    means = sorted(sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(b))
    lo = means[math.floor((1 - level) / 2 * (b - 1))]
    hi = means[math.ceil((1 + level) / 2 * (b - 1))]
    return (lo, hi)


def holm(pvals: dict[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values (monotone, capped at 1)."""
    order = sorted(pvals, key=lambda k: (pvals[k], k))
    m = len(order)
    out: dict[str, float] = {}
    running = 0.0
    for i, k in enumerate(order):
        running = max(running, min(1.0, (m - i) * pvals[k]))
        out[k] = running
    return out


def summarize(pairs: Sequence[Pair], *, n_perm: int, b: int, seed: int, test: bool = True) -> dict:
    tm = task_means(pairs)
    vals = list(tm.values())
    out: dict = {
        "estimate": round(sum(vals) / len(vals), 6) if vals else None,
        "tasks": len(vals),
        "pairs": len(pairs),
        "ci95": [round(x, 6) for x in bootstrap_ci(vals, b, seed)] if vals else None,
        "task_sd": round(statistics_sd(vals), 6) if len(vals) > 1 else None,
    }
    if test:
        out["p_two_sided"] = round(sign_flip_p(vals, n_perm, seed), 6) if vals else None
    by_dom: dict[str, list[Pair]] = defaultdict(list)
    for p in pairs:
        by_dom[p.domain].append(p)
    out["by_domain"] = {
        d: {
            "estimate": round(sum(task_means(ps).values()) / len(task_means(ps)), 6),
            "tasks": len(task_means(ps)),
            "pairs": len(ps),
        }
        for d, ps in sorted(by_dom.items())
    }
    return out


def statistics_sd(vals: Sequence[float]) -> float:
    n = len(vals)
    m = sum(vals) / n
    return math.sqrt(sum((v - m) ** 2 for v in vals) / (n - 1))


# --------------------------------------------------------------------------- descriptive
def propagation_profile(records: Sequence[dict], *, kind: str, loc: str, ctx: str) -> dict:
    rs = [r for r in records if (r["kind"], r["loc"], r["ctx"]) == (kind, loc, ctx)]
    cats = Counter(r.get("propagation") or "unlabelled" for r in rs)
    n = len(rs)
    indet = cats.get("indeterminate", 0) + cats.get("unlabelled", 0)
    return {
        "branches": n,
        "categories": dict(sorted(cats.items())),
        "annotation_coverage": round((n - indet) / n, 4) if n else None,
        "indeterminate": indet,
        "note": "absence of observed propagation is not evidence that propagation did not occur",
    }


def verifier_transitions(records: Sequence[dict], *, kind: str, loc: str, ctx: str) -> dict:
    rs = [
        r
        for r in records
        if (r["kind"], r["loc"], r["ctx"]) == (kind, loc, ctx)
        and r.get("cand_ok") is not None
        and _scored(r)
    ]
    t = Counter(("C" if r["cand_ok"] else "I") + "->" + ("C" if r["final_ok"] else "I") for r in rs)
    dec = Counter(r.get("decision") or "none" for r in rs)
    n_c = t["C->C"] + t["C->I"]
    return {
        "n": len(rs),
        "transitions": dict(sorted(t.items())),
        "decisions": dict(sorted(dec.items())),
        "verifier_induced_degradation_rate": round(t["C->I"] / n_c, 4) if n_c else None,
    }


# --------------------------------------------------------------------------- plan execution
def run_plan(records: Sequence[dict], plan: dict) -> dict:
    st = plan["statistics"]
    n_perm, b, seed = st["n_perm_primary"], st["bootstrap_b"], st["seed"]
    n_perm2 = st["n_perm_secondary"]
    report: dict = {
        "analysis_version": ANALYSIS_VERSION,
        "plan_id": plan["plan_id"],
        "records": len(records),
    }

    primaries: dict[str, dict] = {}
    for h in plan["primary_hypotheses"]:
        c = h["contrast"]
        common = {
            "kind": c["kind"],
            "loc": c["loc"],
            "ctx": c["ctx"],
            "severities": c["severities"],
        }
        pv = c["placebo_variants"]
        pairs, miss = fault_pairs(records, reference="placebo", placebo_variants=pv, **common)
        res = summarize(pairs, n_perm=n_perm, b=b, seed=seed)
        res["missingness"] = dict(miss)
        sens: dict[str, dict] = {}
        for sev in c["severities"]:
            ps, _ = fault_pairs(
                records,
                reference="placebo",
                placebo_variants=pv,
                **{**common, "severities": [sev]},
            )
            sens[f"severity_{sev}"] = summarize(ps, n_perm=n_perm2, b=b, seed=seed)
        ps, _ = fault_pairs(records, reference="placebo", placebo_variants=["a"], **common)
        sens["placebo_variant_a_only"] = summarize(ps, n_perm=n_perm2, b=b, seed=seed)
        ps, _ = fault_pairs(
            records, reference="placebo", placebo_variants=pv, unscored_fault_as=1.0, **common
        )
        sens["unscored_fault_as_success"] = summarize(ps, n_perm=n_perm2, b=b, seed=seed)
        ps, _ = fault_pairs(
            records,
            reference="placebo",
            placebo_variants=pv,
            clean_qualified_only=True,
            **common,
        )
        sens["clean_qualified_sources"] = summarize(ps, n_perm=n_perm2, b=b, seed=seed)
        # Separately reported contrasts (never subtracted from each other).
        ps, m_if = fault_pairs(records, reference="identity", **common)
        clean_vs_fault = summarize(ps, n_perm=n_perm2, b=b, seed=seed)
        clean_vs_fault["missingness"] = dict(m_if)
        ps, m_ip = placebo_vs_identity_pairs(
            records, loc=c["loc"], ctx=c["ctx"], placebo_variants=pv
        )
        clean_vs_placebo = summarize(ps, n_perm=n_perm2, b=b, seed=seed)
        clean_vs_placebo["missingness"] = dict(m_ip)
        primaries[h["id"]] = {
            "primary_fault_vs_placebo": res,
            "clean_vs_fault": clean_vs_fault,
            "clean_vs_placebo": clean_vs_placebo,
            "sensitivity": sens,
            "propagation": propagation_profile(records, kind=c["kind"], loc=c["loc"], ctx=c["ctx"]),
            "verifier": {
                k: verifier_transitions(records, kind=k, loc=c["loc"], ctx=c["ctx"])
                for k in ("identity", "P0", c["kind"])
            },
        }
    ps = {k: v["primary_fault_vs_placebo"]["p_two_sided"] for k, v in primaries.items()}
    if all(p is not None and not math.isnan(p) for p in ps.values()):
        adj = holm(ps)
        alpha = st["familywise_alpha"]
        for k, v in primaries.items():
            est = v["primary_fault_vs_placebo"]["estimate"]
            v["holm_adjusted_p"] = round(adj[k], 6)
            v["supported"] = bool(adj[k] < alpha and est is not None and est > 0)
    report["primary"] = primaries

    sec: dict[str, dict] = {}
    for s in plan["secondary"]:
        if s["type"] == "f1_context_interaction":
            out = {}
            for ref in ("identity", "placebo"):
                pairs, miss = interaction_pairs(
                    records,
                    severities=s["severities"],
                    reference=ref,
                    placebo_variants=["a"],
                )
                out[f"interaction_vs_{ref}"] = {
                    **summarize(pairs, n_perm=n_perm2, b=b, seed=seed),
                    "missingness": dict(miss),
                }
            pairs, _ = interaction_pairs(
                records, severities=s["severities"], reference="identity", solvable_only=True
            )
            out["interaction_vs_identity_solvable_only"] = summarize(
                pairs, n_perm=n_perm2, b=b, seed=seed
            )
            for ctx in ("full", "restricted"):
                ps, miss = fault_pairs(
                    records,
                    kind="F1",
                    loc="L1",
                    ctx=ctx,
                    severities=s["severities"],
                    reference="identity",
                )
                out[f"injection_induced_degradation_{ctx}"] = {
                    **summarize(ps, n_perm=n_perm2, b=b, seed=seed),
                    "missingness": dict(miss),
                }
            ps, miss = restriction_cost_pairs(records)
            out["restriction_induced_degradation_clean"] = {
                **summarize(ps, n_perm=n_perm2, b=b, seed=seed),
                "missingness": dict(miss),
            }
            sec[s["id"]] = out
        elif s["type"] == "fault_vs_placebo":
            pairs, miss = fault_pairs(
                records,
                kind=s["kind"],
                loc=s["loc"],
                ctx=s["ctx"],
                severities=s["severities"],
                reference="placebo",
                placebo_variants=s["placebo_variants"],
            )
            sec[s["id"]] = {
                **summarize(pairs, n_perm=n_perm2, b=b, seed=seed),
                "missingness": dict(miss),
                "propagation": propagation_profile(
                    records, kind=s["kind"], loc=s["loc"], ctx=s["ctx"]
                ),
            }
        else:
            raise ValueError(f"unknown secondary type {s['type']!r}")
    report["secondary"] = sec
    report["labels"] = {
        "primary": "confirmatory only when run on the frozen main-study namespace",
        "secondary": "unadjusted; key secondary tested at its own alpha; others descriptive",
    }
    return report
