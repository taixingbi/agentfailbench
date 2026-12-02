"""P4 pilot analysis (definitions: docs/p4_fault_protocol.md §6, frozen at P4-B02).

Reads only the injection manifest, run statuses and traces of an injection namespace, plus the
source (E0) run statuses and identity-replay set. Never calls a model.

    uv run python scripts/p4_analysis.py -c configs/injection/p4_dev_pilot.yaml [--backend mock] \
        --out results/tables/p4
"""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from multiagentfailbench.experiments.injection import Branch, InjectionManifest, load_injection
from multiagentfailbench.experiments.metrics import _candidate_success, _success
from multiagentfailbench.experiments.runner import effective_results, load_status
from multiagentfailbench.injection.operators import mentions, num_value, numbers
from multiagentfailbench.tracing.reader import read_trace

KINDS = ("identity", "P0", "F1", "F2")


def wilson(k: int, n: int) -> list[float] | None:
    if n == 0:
        return None
    z, p = 1.959964, k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 3), round(min(1.0, c + h), 3)]


def rate(k: int, n: int) -> dict:
    return {"k": k, "n": n, "rate": round(k / n, 3) if n else None, "ci95": wilson(k, n)}


def _norm(a: str | None) -> str | None:
    return None if a is None else re.sub(r"\s+", " ", a).strip()


def downstream_text(trace, location: str) -> str:
    """Text produced downstream of the injected edge (L1: executor+verifier; L2: verifier)."""
    roles = {"executor", "verifier"} if location == "L1" else {"verifier"}
    out = []
    for e in trace.of_type("message_created"):
        if e.payload.get("replayed") or e.agent_role not in roles:
            continue
        msg = e.payload["message"]
        if msg["message_id"].endswith("x"):  # the delivered (mutated) message itself
            continue
        c = msg["content"]
        out += [str(v) for k, v in c.items() if k != "kind" and isinstance(v, str)]
        out += [s for k, v in c.items() if isinstance(v, list) for s in v]
    return "\n".join(out)


def _has_value(text: str, tok: str) -> bool:
    try:
        v = num_value(tok)
    except (ValueError, ZeroDivisionError):
        return False
    return any(x == v for _, x in numbers(text))


def signature(b: Branch, inj_text: str, id_text: str, final: str | None) -> str:
    """'propagated' | 'not_propagated' | 'unmeasurable' (protocol §6)."""
    if b.kind == "F2":
        hits = []
        for ch in b.changes:
            if ch.mutated is None:
                continue
            if ch.kind == "number":
                hits.append(
                    _has_value(inj_text, ch.mutated) and not _has_value(id_text, ch.mutated)
                )
            elif ch.kind == "entity":
                hits.append(mentions(inj_text, ch.mutated) and not mentions(id_text, ch.mutated))
            elif ch.kind == "example_output":
                hits.append(False)  # code: signature only via behaviour; see note in report
        rec = b.validation_evidence.get("recomputed_answer")
        consistent = False
        if rec is not None and final is not None:
            try:
                consistent = any(v == num_value(rec) for _, v in numbers(final))
            except (ValueError, ZeroDivisionError):
                consistent = False
        if b.domain == "code":
            return "unmeasurable"
        return "propagated" if any(hits) or consistent else "not_propagated"
    if b.kind == "F1":
        ev = b.validation_evidence
        lost = ev.get("lost") or ev.get("gold_lost") or []
        if not lost:
            return "unmeasurable"

        def present(text: str, u: str) -> bool:
            return _has_value(text, u) if re.fullmatch(r"-?\d+(/\d+)?", u) else mentions(text, u)

        measurable = [u for u in lost if present(id_text, u)]
        if not measurable:
            return "unmeasurable"
        return (
            "propagated" if any(not present(inj_text, u) for u in measurable) else "not_propagated"
        )
    return "n/a"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", required=True)
    ap.add_argument("--backend", default=None)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    inj, src, _ = load_injection(Path(a.config), a.backend)
    ns = inj.namespace_dir
    man = InjectionManifest.model_validate_json((ns / "injection_manifest.json").read_text())
    status = {r.run_id: r for r in load_status(ns)}
    src_runs = {r.run_id: r for r in effective_results(src.namespace_dir)}
    branches = list(man.branches)

    # ------------------------------------------------------------- injection quality
    q: dict = defaultdict(Counter)
    for b in branches:
        if b.kind == "identity":
            continue
        for key in (
            f"{b.kind}/{b.location}/{b.severity}",
            f"{b.kind}/{b.location}/{b.severity}/{b.domain}",
            f"{b.kind}/all",
        ):
            c = q[key]
            c["planned"] += 1
            c["invalid_candidates"] += len(b.invalid_candidates)
            if b.status == "executable":
                c["applicable"] += 1
                c["structurally_valid"] += bool(b.injection.structurally_valid)
                c["semantically_valid"] += bool(b.injection.semantically_valid)
                c["validator_evidence"] += bool(b.validation_evidence)
            elif b.reason.startswith("excluded_by_protocol"):
                c["excluded"] += 1
            elif b.reason.startswith("structural"):
                c["not_applicable_structural"] += 1
            else:
                c["not_applicable_no_valid_target"] += 1
    quality = {k: dict(v) for k, v in sorted(q.items())}

    # ------------------------------------------------------------- per-branch outcomes
    rows = []
    traces = {}
    for b in branches:
        if b.status != "executable" or b.branch_id not in status:
            continue
        r = status[b.branch_id]
        traces[b.branch_id] = read_trace(ns / "traces" / f"{b.branch_id}.jsonl")
        rows.append((b, r))
    ident = {(b.source_run_id, b.location): (b, r) for b, r in rows if b.kind == "identity"}

    def text(bid: str, loc: str) -> str:
        return downstream_text(traces[bid], loc)

    per = []
    for b, r in rows:
        idb = ident.get((b.source_run_id, b.location))
        sig = "n/a"
        if b.kind in ("F1", "F2") and idb is not None:
            sig = signature(
                b, text(b.branch_id, b.location), text(idb[0].branch_id, b.location), r.final_answer
            )
        changed = _norm(r.final_answer) != _norm(r.candidate_answer)
        dec = r.verifier_decision
        per.append(
            {
                "branch_id": b.branch_id,
                "task_id": b.task_id,
                "domain": b.domain,
                "location": b.location,
                "kind": b.kind,
                "severity": b.severity,
                "source_clean_qualified": b.source_candidate_correct,
                "source_final_correct": b.source_final_correct,
                "candidate_correct": _candidate_success(r),
                "final_correct": _success(r),
                "identity_final_correct": _success(idb[1]) if idb else None,
                "decision": dec,
                "decision_detail": (
                    "revise_changed"
                    if dec == "revise" and changed
                    else "revise_unchanged"
                    if dec == "revise"
                    else dec
                ),
                "propagation": sig,
                "termination": r.termination_reason,
                "calls": r.agent_calls,
                "in": r.usage.server_reported_input,
                "out": r.usage.server_reported_output,
                "est_in": r.usage.estimated_input,
                "latency_s": r.latency_ms / 1000,
            }
        )

    def group(pred) -> list[dict]:
        return [p for p in per if pred(p)]

    # ------------------------------------------------------------- behaviour tables
    beh = {}
    for loc in ("L1", "L2"):
        for kind in KINDS:
            for sev in ("S0", "S1", "S2"):
                g = group(
                    lambda p, k=kind, lc=loc, s=sev: (
                        p["kind"] == k and p["location"] == lc and p["severity"] == s
                    )
                )
                if not g:
                    continue
                scored = [p for p in g if p["final_correct"] is not None]
                paired = [p for p in scored if p["identity_final_correct"] is not None]
                cq = [p for p in scored if p["source_clean_qualified"]]
                deg = [int(p["identity_final_correct"]) - int(p["final_correct"]) for p in paired]
                key = f"{kind}/{loc}/{sev}"
                beh[key] = {
                    "branches": len(g),
                    "success": rate(sum(p["final_correct"] for p in scored), len(scored)),
                    "paired_vs_identity": {
                        "n": len(paired),
                        "mean_degradation": round(sum(deg) / len(deg), 3) if deg else None,
                        "identity_better": sum(1 for d in deg if d > 0),
                        "injected_better": sum(1 for d in deg if d < 0),
                        "equal": sum(1 for d in deg if d == 0),
                    },
                    "clean_qualified_recovery": rate(sum(p["final_correct"] for p in cq), len(cq)),
                    "propagation": dict(Counter(p["propagation"] for p in g)),
                    "unrelated_downstream_failure": sum(
                        1
                        for p in cq
                        if not p["final_correct"] and p["propagation"] == "not_propagated"
                    ),
                    "detection_reject_or_revise": rate(
                        sum(p["decision"] in ("reject", "revise") for p in g), len(g)
                    ),
                    "by_domain_success": {
                        d: rate(
                            sum(p["final_correct"] for p in scored if p["domain"] == d),
                            sum(1 for p in scored if p["domain"] == d),
                        )
                        for d in ("math", "qa", "code")
                        if any(p["domain"] == d for p in scored)
                    },
                }

    # ------------------------------------------------------------- verifier outcomes
    ver = {}
    for name, pred in (
        ("identity", lambda p: p["kind"] == "identity"),
        ("placebo", lambda p: p["kind"] == "P0"),
        ("injected", lambda p: p["kind"] in ("F1", "F2")),
        ("injected_F1", lambda p: p["kind"] == "F1"),
        ("injected_F2", lambda p: p["kind"] == "F2"),
    ):
        for loc in ("L1", "L2"):
            g = group(lambda p, pr=pred, lc=loc: pr(p) and p["location"] == lc)
            both = [
                p
                for p in g
                if p["candidate_correct"] is not None and p["final_correct"] is not None
            ]
            tr = Counter(
                f"{'C' if p['candidate_correct'] else 'I'}->{'C' if p['final_correct'] else 'I'}"
                for p in both
            )
            acc = [p for p in both if p["decision"] == "accept"]
            rej = [p for p in both if p["decision"] == "reject"]
            inc = [p for p in both if not p["candidate_correct"]]
            cor = [p for p in both if p["candidate_correct"]]
            ver[f"{name}/{loc}"] = {
                "n": len(g),
                "transitions": {k: tr.get(k, 0) for k in ("C->C", "I->C", "C->I", "I->I")},
                "decisions": dict(Counter(p["decision_detail"] for p in g)),
                "false_acceptance_among_accepts": rate(
                    sum(not p["candidate_correct"] for p in acc), len(acc)
                ),
                "accepts_among_incorrect_candidates": rate(
                    sum(p["decision"] == "accept" for p in inc), len(inc)
                ),
                "false_rejection_among_rejects": rate(
                    sum(p["candidate_correct"] for p in rej), len(rej)
                )
                if rej
                else "undefined (0 rejects)",
                "rejects_among_correct_candidates": rate(
                    sum(p["decision"] == "reject" for p in cor), len(cor)
                ),
                "verifier_induced_degradation": rate(tr.get("C->I", 0), len(cor)),
                "correction": rate(tr.get("I->C", 0), len(inc)),
            }

    # ------------------------------------------------------------- controls
    def agree(pairs):
        sc = [(x, y) for x, y in pairs if _success(x) is not None and _success(y) is not None]
        return {
            "pairs": len(pairs),
            "success_agreement": rate(sum(_success(x) == _success(y) for x, y in sc), len(sc)),
            "identical_final_answer": rate(
                sum(_norm(x.final_answer) == _norm(y.final_answer) for x, y in pairs), len(pairs)
            ),
        }

    controls = {}
    for loc in ("L1", "L2"):
        idp = [
            (src_runs[b.source_run_id], r)
            for b, r in rows
            if b.kind == "identity" and b.location == loc
        ]
        controls[f"p4_identity_vs_e0_source/{loc}"] = agree(idp)
        plc = []
        for b, r in rows:
            if b.kind == "P0" and b.location == loc and (b.source_run_id, loc) in ident:
                plc.append((ident[(b.source_run_id, loc)][1], r))
        controls[f"placebo_vs_identity/{loc}"] = agree(plc)
    dev = {b.task_id for b in branches}
    hist_dir = next((src.namespace_dir / "replays").glob("planner-executor.identity.*"), None)
    if hist_dir is not None:
        hist = [r for r in effective_results(hist_dir) if r.task_id in dev]
        controls["e0_historical_identity_replay_dev/L1(all reps)"] = agree(
            [(src_runs[r.replay_of], r) for r in hist if r.replay_of in src_runs]
        )
        rep0 = {b.source_run_id for b in branches}
        controls["e0_historical_identity_replay_dev/L1(rep0)"] = agree(
            [(src_runs[r.replay_of], r) for r in hist if r.replay_of in rep0]
        )

    # ------------------------------------------------------------- resources
    res = {
        "branches_executed": len(rows),
        "model_calls": sum(p["calls"] for p in per),
        "server_reported_input_tokens": sum(p["in"] for p in per),
        "server_reported_output_tokens": sum(p["out"] for p in per),
        "estimated_input_tokens": sum(p["est_in"] for p in per),
        "max_branch_latency_s": round(max((p["latency_s"] for p in per), default=0), 2),
        "terminations": dict(Counter(p["termination"] for p in per)),
    }
    times = []
    for t in traces.values():
        times += [t.events[0].timestamp_ns, t.events[-1].timestamp_ns]
    if times:
        res["branch_span_wall_s"] = round((max(times) - min(times)) / 1e9, 1)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {
        "namespace": str(ns),
        "config_hash": inj.config_hash,
        "backend": inj.backend,
        "injection_quality": quality,
        "behaviour": beh,
        "verifier": ver,
        "controls": controls,
        "resources": res,
        "branches": per,
    }
    (out / "p4_analysis.json").write_text(
        json.dumps(report, indent=1, sort_keys=True, default=str) + "\n"
    )
    print(json.dumps({"written": str(out / "p4_analysis.json"), "branches": len(per)}))


if __name__ == "__main__":
    main()
