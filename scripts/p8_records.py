"""P8: assemble the state-level record table from the P8 namespaces (no model calls).

One record per decision state (p8_b3 reps 0-1). Fields are grouped as:
- `obs_*`: observable at decision time (allowed as controller/predictor features);
- `y_*`: outcomes scored by the evaluators (labels only; never features);
- `cost_*`: realized calls, server-reported tokens and latency of each action;
- `ctl_*`: placebo / identity control outcomes (B06).
Topology arms are written per task × repetition to a second table.

    uv run python scripts/p8_records.py [--mock] --out results/tables/p8/p8_records.json
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from multiagentfailbench.config import load_experiment
from multiagentfailbench.experiments.metrics import _candidate_success, _success
from multiagentfailbench.experiments.p8_branches import load_p8_branches
from multiagentfailbench.experiments.runner import effective_results
from multiagentfailbench.tracing.reader import read_trace

OBS_PREFIX = "obs_"


def role_usage(trace) -> dict:
    out = defaultdict(lambda: {"in": 0, "out": 0, "lat": 0.0, "calls": 0})
    for e in trace.events:
        if e.event_type == "model_response" and e.agent_role:
            u = e.payload["usage"]
            d = out[e.agent_role]
            d["in"] += u.get("input_tokens") or 0
            d["out"] += u.get("output_tokens") or 0
            d["lat"] += e.payload.get("latency_ms") or 0.0
            d["calls"] += 1
    return out


def cost(r, trace) -> dict:
    u = role_usage(trace)
    return {
        "calls": r.agent_calls,
        "in": sum(v["in"] for v in u.values()),
        "out": sum(v["out"] for v in u.values()),
        "latency_ms": round(r.latency_ms, 1),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    bk = "mock" if a.mock else None
    split = json.loads(Path("data/manifests/p8_split.json").read_text())["subsets"]
    which = {t: "dev" for t in split["p8_dev"]} | {t: "eval" for t in split["p8_eval"]}

    b3 = load_experiment(Path("configs/experiments/p8_b3.yaml"), bk)
    dom = {t.task_id: t.domain for t in b3.tasks}
    runs = {r.run_id: r for r in effective_results(b3.namespace_dir)}
    by_task_rep = {(r.task_id, r.repetition): r for r in runs.values()}

    p8, _, _ = load_p8_branches(Path("configs/p8/p8_branches.yaml"), bk)
    man = json.loads((p8.namespace_dir / "branch_manifest.json").read_text())["branches"]
    bstat = {r.run_id: r for r in effective_results(p8.namespace_dir)}
    branches = defaultdict(dict)
    for b in man:
        r = bstat.get(b["branch_id"])
        branches[b["source_run_id"]][b["cell"]] = (b, r)

    sig_root = Path("results/raw/p8_signals")
    sig = defaultdict(dict)
    for ns in sorted(sig_root.glob("*")):
        cfg = json.loads((ns / "config.json").read_text())
        if cfg["source_config_hash"] != b3.config_hash:
            continue
        for ln in (ns / "signals.jsonl").read_text().splitlines():
            if ln.strip():
                x = json.loads(ln)
                sig[x["run_id"]][x["kind"]] = x

    states = []
    for (tid, rep), r in sorted(by_task_rep.items()):
        if rep not in (0, 1):
            continue
        tr = read_trace(b3.namespace_dir / "traces" / f"{r.run_id}.jsonl")
        msgs = tr.messages()
        plan = next((m.content for m in msgs if m.sender == "planner"), None)
        cand = next((m.content for m in msgs if m.sender == "executor"), None)
        verd = next((m.content for m in msgs if m.sender == "verifier"), None)
        u = role_usage(tr)
        s = sig.get(r.run_id, {})
        det = (s.get("det") or {}).get("parsed") or {}
        rec = {
            "run_id": r.run_id,
            "task_id": tid,
            "split": which[tid],
            "domain": dom[tid],
            "rep": rep,
            "termination": r.termination_reason,
            # observable at decision time
            "obs_domain_math": int(dom[tid] == "math"),
            "obs_decision_accept": int(r.verifier_decision == "accept"),
            "obs_decision_revise": int(r.verifier_decision == "revise"),
            "obs_decision_reject": int(r.verifier_decision == "reject"),
            "obs_answer_changed": int(
                r.final_answer is not None and r.final_answer != r.candidate_answer
            ),
            "obs_plan_facts": len(plan.facts) if plan else 0,
            "obs_plan_subtasks": len(plan.subtasks) if plan else 0,
            "obs_cand_reasoning_chars": len(cand.reasoning) if cand else 0,
            "obs_cand_intermediate_n": len(cand.intermediate) if cand else 0,
            "obs_cand_answer_chars": len(cand.answer or "") if cand else 0,
            "obs_verifier_rationale_chars": len(verd.rationale) if verd else 0,
            "obs_exec_out_tokens": u["executor"]["out"],
            "obs_verifier_out_tokens": u["verifier"]["out"],
            "obs_planner_out_tokens": u["planner"]["out"],
            "obs_det_reject": None if not det else int(det.get("decision") == "reject"),
            "obs_det_confidence": None if not det else det.get("confidence"),
            "obs_p_cand": (s.get("score_cand") or {}).get("p_yes"),
            "obs_p_final": (s.get("score_final") or {}).get("p_yes"),
            # labels
            "y_c0": _candidate_success(r),
            "y_keep": _success(r),
            "cost_source": cost(r, tr),
            "cost_roles": {k: dict(v) for k, v in u.items()},
            "cost_signals": {
                k: {
                    "in": (s.get(k) or {}).get("usage", {}).get("prompt_tokens"),
                    "out": (s.get(k) or {}).get("usage", {}).get("completion_tokens"),
                    "latency_ms": (s.get(k) or {}).get("latency_ms"),
                }
                for k in ("det", "score_cand", "score_final")
            },
        }
        # recovery actions
        for cell, key in (("act_reverify", "reverify"), ("act_retry_executor", "retry")):
            b, br = branches.get(r.run_id, {}).get(cell, (None, None))
            rec[f"y_{key}"] = _success(br) if br is not None else None
            rec[f"y_{key}_cand"] = _candidate_success(br) if br is not None else None
            if br is not None:
                btr = read_trace(p8.namespace_dir / "traces" / f"{br.run_id}.jsonl")
                rec[f"cost_{key}"] = cost(br, btr)
            else:
                rec[f"cost_{key}"] = None
        rp = by_task_rep.get((tid, rep + 2))
        rec["y_replan"] = _success(rp) if rp is not None else None
        rec["cost_replan"] = (
            cost(rp, read_trace(b3.namespace_dir / "traces" / f"{rp.run_id}.jsonl"))
            if rp is not None
            else None
        )
        for cell in (
            "ctl_identity_L1",
            "ctl_identity_L2",
            "ctl_p0a_L1",
            "ctl_p0a_L2",
            "ctl_p0d_L1",
            "ctl_p0d_L2",
        ):
            b, br = branches.get(r.run_id, {}).get(cell, (None, None))
            rec[cell] = None if br is None else _success(br)
            rec[cell + "_status"] = None if b is None else b["status"]
            rec[cell + "_final"] = None if br is None else br.final_answer
        rec["y_keep_final_answer"] = r.final_answer
        states.append(rec)

    topo_rows = []
    for name in ("p8_topology", "p8_strong_single"):
        e = load_experiment(Path(f"configs/experiments/{name}.yaml"), bk)
        for r in effective_results(e.namespace_dir):
            tr = read_trace(e.namespace_dir / "traces" / f"{r.run_id}.jsonl")
            topo_rows.append(
                {
                    "arm": r.condition_id,
                    "task_id": r.task_id,
                    "split": which[r.task_id],
                    "domain": dom[r.task_id],
                    "rep": r.repetition,
                    "ok": _success(r),
                    "cand_ok": _candidate_success(r),
                    "decision": r.verifier_decision,
                    **cost(r, tr),
                }
            )
    for st in states:  # T1 (planner+executor) and T3 (B3) from the B3 states
        c = st["cost_source"]
        for arm, ok in (("t1_planner_executor", st["y_c0"]), ("t3_b3", st["y_keep"])):
            topo_rows.append(
                {
                    "arm": arm,
                    "task_id": st["task_id"],
                    "split": st["split"],
                    "domain": st["domain"],
                    "rep": st["rep"],
                    "ok": ok,
                    "cand_ok": None,
                    "decision": None,
                    "calls": 2 if arm.startswith("t1") else c["calls"],
                    "in": None if arm.startswith("t1") else c["in"],
                    "out": None if arm.startswith("t1") else c["out"],
                    "latency_ms": None if arm.startswith("t1") else c["latency_ms"],
                }
            )
    out = {
        "label": "P8 EXPLORATORY records" + (" (MOCK)" if a.mock else ""),
        "namespaces": {
            "b3": str(b3.namespace_dir),
            "branches": str(p8.namespace_dir),
        },
        "obs_features": sorted(k for k in states[0] if k.startswith(OBS_PREFIX)) if states else [],
        "states": states,
        "topology": sorted(topo_rows, key=lambda x: (x["arm"], x["task_id"], x["rep"])),
    }
    p = Path(a.out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print(len(states), "states;", len(topo_rows), "topology rows ->", p)


if __name__ == "__main__":
    main()
