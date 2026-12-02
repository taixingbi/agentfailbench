"""P5-B04 analysis of the protocol-v2 pilot (definitions: docs/p5_fault_protocol_v2.md §4–§7).

Reads only the v2 injection namespace (manifest, run statuses, traces), the E0 source statuses
and references (taxonomy evidence, evaluator side). Never calls a model.

    uv run python scripts/p5_analysis.py -c configs/injection/p5_dev_pilot_v2.yaml --out DIR
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from multiagentfailbench.evaluators import ReferenceStore
from multiagentfailbench.evaluators.answer_keys import answer_key_for
from multiagentfailbench.evaluators.propagation import CATEGORIES, BranchEvidence, classify
from multiagentfailbench.experiments.injection_v2 import InjectionManifestV2, load_injection_v2
from multiagentfailbench.experiments.metrics import _candidate_success, _success
from multiagentfailbench.experiments.runner import load_status
from multiagentfailbench.tracing.reader import read_trace

B = 2000


def downstream(trace, location: str) -> str:
    roles = {"executor", "verifier"} if location == "L1" else {"verifier"}
    out = []
    for e in trace.of_type("message_created"):
        if e.payload.get("replayed") or e.agent_role not in roles:
            continue
        msg = e.payload["message"]
        if msg["message_id"].endswith("x"):
            continue
        c = msg["content"]
        out += [str(v) for k, v in c.items() if k != "kind" and isinstance(v, str)]
        out += [s for v in c.values() if isinstance(v, list) for s in v]
    return "\n".join(out)


def boot(per_task: dict[str, list[float]], seed: int) -> dict:
    """Task-clustered mean of within-task means + percentile bootstrap (resample tasks)."""
    tasks = sorted(t for t, v in per_task.items() if v)
    if not tasks:
        return {"tasks": 0}
    means = {t: sum(per_task[t]) / len(per_task[t]) for t in tasks}
    point = sum(means.values()) / len(tasks)
    rng = random.Random(seed)
    bs = sorted(
        sum(means[tasks[rng.randrange(len(tasks))]] for _ in tasks) / len(tasks) for _ in range(B)
    )
    return {
        "tasks": len(tasks),
        "units": sum(len(per_task[t]) for t in tasks),
        "estimate": round(point, 4),
        "ci95": [round(bs[int(0.025 * B)], 4), round(bs[min(B - 1, int(0.975 * B))], 4)],
    }


def norm(a):
    return None if a is None else re.sub(r"\s+", " ", a).strip().lower()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", required=True)
    ap.add_argument("--backend", default=None)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    inj, src, _ = load_injection_v2(Path(a.config), a.backend)
    seed = src.config.seed
    ns = inj.namespace_dir
    m = InjectionManifestV2.model_validate_json((ns / "injection_manifest.json").read_text())
    status = {r.run_id: r for r in load_status(ns)}
    store = ReferenceStore.load(src.config.tasks.references_path)
    rows = []
    for b in m.branches:
        if b.status != "executable" or b.branch_id not in status:
            continue
        r = status[b.branch_id]
        rows.append((b, r, read_trace(ns / "traces" / f"{b.branch_id}.jsonl")))
    ident = {
        (b.source_run_id, b.location, b.context): (b, r, t)
        for b, r, t in rows
        if b.kind == "identity"
    }

    # ------------------------------------------------------------- per-branch records
    recs = []
    for b, r, t in rows:
        task = src.task(b.task_id)
        key = answer_key_for(task.evaluator_type)
        idt = ident.get((b.source_run_id, b.location, b.context))
        rec = {
            "branch_id": b.branch_id,
            "task_id": b.task_id,
            "domain": b.domain,
            "source": b.source_run_id,
            "rep": b.repetition,
            "loc": b.location,
            "ctx": b.context,
            "kind": b.kind,
            "variant": b.variant,
            "sev": b.severity,
            "solvable": b.restricted_solvable,
            "final": r.final_answer,
            "final_ok": _success(r),
            "cand_ok": _candidate_success(r),
            "decision": r.verifier_decision,
            "changed": norm(r.final_answer) != norm(r.candidate_answer),
            "id_final": idt[1].final_answer if idt else None,
            "id_ok": _success(idt[1]) if idt else None,
            "id_cand_ok": _candidate_success(idt[1]) if idt else None,
            "src_cand_ok": b.source_candidate_correct,
            "calls": r.agent_calls,
            "in": r.usage.server_reported_input,
            "out": r.usage.server_reported_output,
            "term": r.termination_reason,
            "key_change": None,
            "propagation": None,
            "prop_evidence": None,
        }
        if idt is not None and b.kind != "identity":
            ka = key(r.final_answer) if r.final_answer else None
            kb = key(idt[1].final_answer) if idt[1].final_answer else None
            rec["key_change"] = ka != kb
        if b.kind in ("F1", "F2") and idt is not None:
            ref = store.get(task.reference_id)
            corrupted = None
            if b.kind == "F2" and b.location == "L2" and b.severity == "S2":
                corrupted = (b.delivered_content or {}).get("answer")
            ev = BranchEvidence(
                kind=b.kind,
                location=b.location,
                severity=b.severity,
                domain=b.domain,
                changes=[c.model_dump() for c in b.changes],
                validation_evidence=b.validation_evidence,
                injected_text=downstream(t, b.location),
                identity_text=downstream(idt[2], b.location),
                injected_final=r.final_answer,
                identity_final=idt[1].final_answer,
                injected_final_correct=_success(r),
                identity_final_correct=_success(idt[1]),
                candidate_seen_correct=_candidate_success(r),
                corrupted_answer=corrupted,
                reference_rationale=str(ref.extra.get("rationale", "")),
                answer_key=key,
            )
            cat, pev = classify(ev)
            rec["propagation"], rec["prop_evidence"] = cat, pev
        recs.append(rec)

    def cell(r):
        v = r["variant"] or ""
        return f"{r['kind']}{v}/{r['loc']}/{r['ctx']}/{r['sev']}"

    # ------------------------------------------------------------- injection quality
    quality: dict = defaultdict(Counter)
    for b in m.branches:
        if b.kind == "identity":
            continue
        for k in (
            f"{b.kind}{b.variant or ''}/{b.location}/{b.context}/{b.severity}",
            f"{b.kind}/all",
            f"{b.kind}/{b.domain}",
        ):
            q = quality[k]
            q["planned"] += 1
            q["invalid_candidates"] += len(b.invalid_candidates)
            for reason in b.invalid_candidates:
                lab = (
                    reason.split(":")[0]
                    if reason.startswith(("operator", "structural"))
                    else reason
                )
                q[f"invalid:{lab}"] += 1
            if b.status == "executable":
                q["applicable"] += 1
            else:
                q["na:" + (b.reason.split(":")[0])] += 1
    # ------------------------------------------------------------- paired cells vs identity
    paired = {}
    for c in sorted({cell(r) for r in recs if r["kind"] != "identity"}):
        g = [
            r for r in recs if cell(r) == c and r["final_ok"] is not None and r["id_ok"] is not None
        ]
        per_deg: dict = defaultdict(list)
        per_imp: dict = defaultdict(list)
        per_net: dict = defaultdict(list)
        for r in g:
            per_deg[r["task_id"]].append(float(r["id_ok"] and not r["final_ok"]))
            per_imp[r["task_id"]].append(float(r["final_ok"] and not r["id_ok"]))
            per_net[r["task_id"]].append(float(r["id_ok"]) - float(r["final_ok"]))
        cq = [r for r in g if r["id_ok"]]
        paired[c] = {
            "n": len(g),
            "tsr_injected": round(sum(r["final_ok"] for r in g) / len(g), 4) if g else None,
            "tsr_identity": round(sum(r["id_ok"] for r in g) / len(g), 4) if g else None,
            "clean_to_fault_degradation": boot(per_deg, seed),
            "fault_to_clean_improvement": boot(per_imp, seed),
            "net_success_change": boot(per_net, seed),
            "counts": {
                "C->C": sum(1 for r in g if r["id_ok"] and r["final_ok"]),
                "C->I": sum(1 for r in g if r["id_ok"] and not r["final_ok"]),
                "I->C": sum(1 for r in g if not r["id_ok"] and r["final_ok"]),
                "I->I": sum(1 for r in g if not r["id_ok"] and not r["final_ok"]),
            },
            "conditional_recovery_given_identity_correct": [
                sum(r["final_ok"] for r in cq),
                len(cq),
            ],
        }
    # ------------------------------------------------------------- placebo (4 measures)
    placebo = {}
    for c in [*sorted({cell(r) for r in recs if r["kind"] == "P0"}), "P0/all"]:
        g = [
            r
            for r in recs
            if r["kind"] == "P0" and r["id_final"] is not None and (c == "P0/all" or cell(r) == c)
        ]
        placebo[c] = {
            "n": len(g),
            "exact_answer_text_change": sum(r["final"] != r["id_final"] for r in g),
            "normalized_answer_change": sum(norm(r["final"]) != norm(r["id_final"]) for r in g),
            "answer_key_change": sum(bool(r["key_change"]) for r in g),
            "correctness_change": sum(r["final_ok"] != r["id_ok"] for r in g),
            "correctness_change_rate": boot(
                {
                    t: [float(r["final_ok"] != r["id_ok"]) for r in g if r["task_id"] == t]
                    for t in {r["task_id"] for r in g}
                },
                seed,
            ),
        }
    # ------------------------------------------------------------- propagation
    prop = {}
    for c in sorted({cell(r) for r in recs if r["kind"] in ("F1", "F2")}):
        g = [r for r in recs if cell(r) == c]
        cnt = Counter(r["propagation"] for r in g)
        prop[c] = {
            "n": len(g),
            **{k: cnt.get(k, 0) for k in CATEGORIES},
            "annotation_coverage": round(1 - cnt.get("indeterminate", 0) / len(g), 3)
            if g
            else None,
        }
    # ------------------------------------------------------------- context interaction (F1 L1)
    ctx = {}
    for sev in ("S1", "S2", "pooled"):
        for subset in ("all_sources", "solvable_sources"):
            per_full, per_res, per_int = defaultdict(list), defaultdict(list), defaultdict(list)
            n_pairs = 0
            for src_id in sorted({r["source"] for r in recs}):
                for s in ("S1", "S2") if sev == "pooled" else (sev,):

                    def get(cx, kind, src_id=src_id, s=s):
                        return next(
                            (
                                r
                                for r in recs
                                if r["source"] == src_id
                                and r["loc"] == "L1"
                                and r["ctx"] == cx
                                and r["kind"] == kind
                                and (kind == "identity" or r["sev"] == s)
                            ),
                            None,
                        )

                    c00, c01, c10, c11 = (
                        get("full", "identity"),
                        get("full", "F1"),
                        get("restricted", "identity"),
                        get("restricted", "F1"),
                    )
                    if None in (c00, c01, c10, c11) or None in (
                        c00["final_ok"],
                        c01["final_ok"],
                        c10["final_ok"],
                        c11["final_ok"],
                    ):
                        continue
                    if subset == "solvable_sources" and not c10["solvable"]:
                        continue
                    n_pairs += 1
                    t = c00["task_id"]
                    df = float(c00["final_ok"]) - float(c01["final_ok"])
                    dr = float(c10["final_ok"]) - float(c11["final_ok"])
                    per_full[t].append(df)
                    per_res[t].append(dr)
                    per_int[t].append(dr - df)
            ctx[f"{sev}/{subset}"] = {
                "matched_source_pairs": n_pairs,
                "delta_full": boot(per_full, seed),
                "delta_restricted": boot(per_res, seed),
                "context_interaction": boot(per_int, seed),
            }
    # clean context effect C00 vs C10 (restriction itself)
    restr = defaultdict(list)
    for r in recs:
        if r["kind"] == "identity" and r["loc"] == "L1" and r["ctx"] == "restricted":
            full = next(
                (
                    x
                    for x in recs
                    if x["source"] == r["source"]
                    and x["kind"] == "identity"
                    and x["loc"] == "L1"
                    and x["ctx"] == "full"
                ),
                None,
            )
            if full and None not in (full["final_ok"], r["final_ok"]):
                restr[r["task_id"]].append(float(full["final_ok"]) - float(r["final_ok"]))
    ctx["clean_restriction_cost_C00_minus_C10"] = boot(restr, seed)
    ctx["tsr"] = {
        name: [sum(r["final_ok"] for r in g), len(g)]
        for name, g in (
            (
                "C00",
                [
                    r
                    for r in recs
                    if r["kind"] == "identity" and r["loc"] == "L1" and r["ctx"] == "full"
                ],
            ),
            (
                "C10",
                [
                    r
                    for r in recs
                    if r["kind"] == "identity" and r["loc"] == "L1" and r["ctx"] == "restricted"
                ],
            ),
            (
                "C10_solvable",
                [
                    r
                    for r in recs
                    if r["kind"] == "identity"
                    and r["loc"] == "L1"
                    and r["ctx"] == "restricted"
                    and r["solvable"]
                ],
            ),
            (
                "C01_S1",
                [
                    r
                    for r in recs
                    if r["kind"] == "F1"
                    and r["loc"] == "L1"
                    and r["ctx"] == "full"
                    and r["sev"] == "S1"
                ],
            ),
            (
                "C01_S2",
                [
                    r
                    for r in recs
                    if r["kind"] == "F1"
                    and r["loc"] == "L1"
                    and r["ctx"] == "full"
                    and r["sev"] == "S2"
                ],
            ),
            (
                "C11_S1",
                [
                    r
                    for r in recs
                    if r["kind"] == "F1"
                    and r["loc"] == "L1"
                    and r["ctx"] == "restricted"
                    and r["sev"] == "S1"
                ],
            ),
            (
                "C11_S2",
                [
                    r
                    for r in recs
                    if r["kind"] == "F1"
                    and r["loc"] == "L1"
                    and r["ctx"] == "restricted"
                    and r["sev"] == "S2"
                ],
            ),
        )
    }
    # ------------------------------------------------------------- verifier
    ver = {}
    for name, pred in (
        ("identity", lambda r: r["kind"] == "identity"),
        ("placebo", lambda r: r["kind"] == "P0"),
        ("F1", lambda r: r["kind"] == "F1"),
        ("F2", lambda r: r["kind"] == "F2"),
    ):
        for loc in ("L1", "L2"):
            for cx in ("full", "restricted"):
                g = [
                    r
                    for r in recs
                    if pred(r)
                    and r["loc"] == loc
                    and r["ctx"] == cx
                    and r["cand_ok"] is not None
                    and r["final_ok"] is not None
                ]
                if not g:
                    continue
                cor = [r for r in g if r["cand_ok"]]
                inc = [r for r in g if not r["cand_ok"]]
                acc = [r for r in g if r["decision"] == "accept"]
                rej = [r for r in g if r["decision"] == "reject"]
                ver[f"{name}/{loc}/{cx}"] = {
                    "n": len(g),
                    "C->C": sum(1 for r in cor if r["final_ok"]),
                    "C->I": sum(1 for r in cor if not r["final_ok"]),
                    "I->C": sum(1 for r in inc if r["final_ok"]),
                    "I->I": sum(1 for r in inc if not r["final_ok"]),
                    "accept": len(acc),
                    "revise_changed": sum(
                        1 for r in g if r["decision"] == "revise" and r["changed"]
                    ),
                    "revise_unchanged": sum(
                        1 for r in g if r["decision"] == "revise" and not r["changed"]
                    ),
                    "reject": len(rej),
                    "incorrect_among_accepts": [sum(1 for r in acc if not r["cand_ok"]), len(acc)],
                    "accepts_among_incorrect": [
                        sum(1 for r in inc if r["decision"] == "accept"),
                        len(inc),
                    ],
                    "correct_among_rejects": [sum(1 for r in rej if r["cand_ok"]), len(rej)],
                    "rejects_among_correct": [
                        sum(1 for r in cor if r["decision"] == "reject"),
                        len(cor),
                    ],
                    "verifier_induced_degradation": [
                        sum(1 for r in cor if not r["final_ok"]),
                        len(cor),
                    ],
                    "correction": [sum(1 for r in inc if r["final_ok"]), len(inc)],
                }
    # ------------------------------------------------------------- identity noise vs E0
    from multiagentfailbench.experiments.runner import effective_results

    e0 = {r.run_id: r for r in effective_results(src.namespace_dir)}
    noise = {}
    for loc, cx in (("L1", "full"), ("L2", "full"), ("L1", "restricted")):
        g = [r for r in recs if r["kind"] == "identity" and r["loc"] == loc and r["ctx"] == cx]
        sc = [
            (r, e0[r["source"]])
            for r in g
            if r["final_ok"] is not None and _success(e0[r["source"]]) is not None
        ]
        noise[f"{loc}/{cx}"] = {
            "n": len(g),
            "success_agreement_with_e0": [
                sum(r["final_ok"] == _success(s) for r, s in sc),
                len(sc),
            ],
            "identical_final_with_e0": [
                sum(norm(r["final"]) == norm(s.final_answer) for r, s in sc),
                len(sc),
            ],
        }
    # ------------------------------------------------------------- resources / sizing inputs
    res = {
        "branches": len(recs),
        "calls": sum(r["calls"] for r in recs),
        "input_tokens": sum(r["in"] for r in recs),
        "output_tokens": sum(r["out"] for r in recs),
        "terminations": dict(Counter(r["term"] for r in recs)),
        "per_call_mean_in": round(
            sum(r["in"] for r in recs) / max(1, sum(r["calls"] for r in recs)), 1
        ),
        "per_call_mean_out": round(
            sum(r["out"] for r in recs) / max(1, sum(r["calls"] for r in recs)), 1
        ),
        "trace_bytes": sum(
            (ns / "traces" / f"{r['branch_id']}.jsonl").stat().st_size for r in recs
        ),
    }
    applic = {}
    for b in m.branches:
        if b.kind in ("F1", "F2"):
            k = f"{b.kind}/{b.location}/{b.context}/{b.severity}/{b.domain}"
            applic.setdefault(k, [0, 0])
            applic[k][1] += 1
            applic[k][0] += b.status == "executable"
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {
        "namespace": str(ns),
        "config_hash": inj.config_hash,
        "backend": inj.backend,
        "injection_quality": {k: dict(v) for k, v in sorted(quality.items())},
        "applicability_by_domain": applic,
        "paired_vs_identity": paired,
        "placebo": placebo,
        "propagation": prop,
        "context": ctx,
        "verifier": ver,
        "identity_noise_vs_e0": noise,
        "resources": res,
        "branches": recs,
    }
    (out / "p5_analysis.json").write_text(
        json.dumps(report, indent=1, sort_keys=True, default=str) + "\n"
    )
    print(json.dumps({"written": str(out / "p5_analysis.json"), "branches": len(recs)}))


if __name__ == "__main__":
    main()
