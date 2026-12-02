"""P5-B02: known-expected behaviour of the protocol-v2 mock smoke (infrastructure only).

Mock semantics: the executor always answers "0" for pilot tasks, the verifier always ACCEPTs,
and free text embeds a digest of the agent's whole input. Hence, exactly:
  E1  L1 branches (both contexts): final answer "0".
  E2  L2 identity / P0 / F1 / F2-S1: final correctness == the E0 source candidate's.
  E3  L2 F2-S2: final correctness False.
  E4  non-identity branches change the receiver's input vs the matched identity branch.
  E5  full-context identity: receiver input identical to E0's for that agent.
  E6  restricted identity: executor input differs from the full identity (only the TASK text).
  E7  traffic monitor: every session clean (counter delta == own calls), >= 2 samples.

    uv run python scripts/p5_mock_smoke_check.py -c configs/injection/p5_dev_pilot_v2.yaml --out DIR
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from multiagentfailbench.canonical import canonical_json
from multiagentfailbench.experiments.injection_v2 import InjectionManifestV2, load_injection_v2
from multiagentfailbench.experiments.metrics import _success
from multiagentfailbench.experiments.runner import load_status
from multiagentfailbench.tracing.reader import read_trace


def ctx_of(trace, role):
    return next(e for e in trace.of_type("agent_invocation") if e.agent_role == role).payload[
        "context"
    ]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    inj, src, _ = load_injection_v2(Path(a.config), "mock")
    ns = inj.namespace_dir
    m = InjectionManifestV2.model_validate_json((ns / "injection_manifest.json").read_text())
    status = {r.run_id: r for r in load_status(ns)}
    ex = [b for b in m.branches if b.status == "executable"]
    ident = {(b.source_run_id, b.location, b.context): b for b in ex if b.kind == "identity"}
    tr = {b.branch_id: read_trace(ns / "traces" / f"{b.branch_id}.jsonl") for b in ex}
    n = dict.fromkeys(("E1", "E2", "E3", "E4", "E5", "E6", "E7"), 0)
    fails: list[str] = []
    for b in ex:
        r = status.get(b.branch_id)
        if r is None:
            fails.append(f"{b.branch_id}: not executed")
            continue
        recv = b.edge[1]
        ctx = ctx_of(tr[b.branch_id], recv)
        if b.location == "L1":
            n["E1"] += 1
            if r.final_answer != "0":
                fails.append(f"E1 {b.branch_id}")
        elif b.kind == "F2" and b.severity == "S2":
            n["E3"] += 1
            if _success(r) is not False:
                fails.append(f"E3 {b.branch_id}")
        else:
            n["E2"] += 1
            if _success(r) != b.source_candidate_correct:
                fails.append(f"E2 {b.branch_id}")
        if b.kind == "identity" and b.context == "full":
            n["E5"] += 1
            s = read_trace(src.namespace_dir / "traces" / f"{b.source_run_id}.jsonl")
            if canonical_json(ctx) != canonical_json(ctx_of(s, recv)):
                fails.append(f"E5 {b.branch_id}")
        elif b.kind == "identity":
            n["E6"] += 1
            full = ident[(b.source_run_id, "L1", "full")]
            if canonical_json(ctx) == canonical_json(ctx_of(tr[full.branch_id], "executor")):
                fails.append(f"E6 {b.branch_id}")
        else:
            n["E4"] += 1
            idb = ident[(b.source_run_id, b.location, b.context)]
            if canonical_json(ctx) == canonical_json(ctx_of(tr[idb.branch_id], recv)):
                fails.append(f"E4 {b.branch_id}")
    sessions = [json.loads(x) for x in (ns / "sessions.jsonl").read_text().splitlines() if x]
    for s in sessions:
        n["E7"] += 1
        t = s["traffic"]
        if not (t["clean"] and t["samples"] >= 2):
            fails.append(f"E7 {s['session']}: {t}")
    report = {
        "checks": n,
        "failures": fails,
        "sessions": sessions,
        "ok": not fails and len(status) == len(ex),
    }
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "p5_mock_smoke_check.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report)[:1500])


if __name__ == "__main__":
    main()
