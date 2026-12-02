"""P4-B04: known-expected downstream behaviour of the mock injection smoke (infrastructure only).

Mock semantics (configs/models/mock.yaml): the executor always answers "0" for pilot tasks, the
verifier always ACCEPTs, and every free-text field embeds a digest of the agent's full input.
Hence, exactly:
  E1  L1 branches: final answer "0" for every branch -> paired success difference 0.
  E2  L2 identity / P0 / F1 / F2-S1: the delivered answer is unchanged and accepted, so final
      correctness == the E0 source candidate's correctness.
  E3  L2 F2-S2 (answer corrupted, validator: scored wrong): final correctness False, always.
  E4  every non-identity branch changes the receiver's input -> its receiver digest differs from
      the identity branch of the same source and location (the injected message is visible).
  E5  identity branches: the receiver's input equals the one recorded in E0 for that agent
      (same upstream, same message), so the mock digest equals the digest of the E0 context.

    uv run python scripts/p4_mock_smoke_check.py -c configs/injection/p4_dev_pilot.yaml --out DIR
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from multiagentfailbench.canonical import canonical_json, sha256_hex
from multiagentfailbench.experiments.injection import InjectionManifest, load_injection
from multiagentfailbench.experiments.metrics import _success
from multiagentfailbench.experiments.runner import load_status
from multiagentfailbench.tracing.reader import read_trace


def receiver_context(trace, role: str):
    ev = next(e for e in trace.of_type("agent_invocation") if e.agent_role == role)
    return ev.payload["context"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    inj, src, _ = load_injection(Path(a.config), "mock")
    ns = inj.namespace_dir
    man = InjectionManifest.model_validate_json((ns / "injection_manifest.json").read_text())
    status = {r.run_id: r for r in load_status(ns)}
    ex = [b for b in man.branches if b.status == "executable"]
    ident = {(b.source_run_id, b.location): b for b in ex if b.kind == "identity"}
    fails: list[str] = []
    n = {"E1": 0, "E2": 0, "E3": 0, "E4": 0, "E5": 0}
    for b in ex:
        r = status.get(b.branch_id)
        if r is None:
            fails.append(f"{b.branch_id}: not executed")
            continue
        tr = read_trace(ns / "traces" / f"{b.branch_id}.jsonl")
        receiver = b.edge[1]
        ctx = receiver_context(tr, receiver)
        if b.location == "L1":
            n["E1"] += 1
            if r.final_answer != "0":
                fails.append(f"E1 {b.branch_id}: final {r.final_answer!r}")
        elif b.kind == "F2" and b.severity == "S2":
            n["E3"] += 1
            if _success(r) is not False:
                fails.append(f"E3 {b.branch_id}: corrupted answer scored {_success(r)}")
        else:
            n["E2"] += 1
            if _success(r) != b.source_candidate_correct:
                fails.append(
                    f"E2 {b.branch_id}: {_success(r)} != source {b.source_candidate_correct}"
                )
        if b.kind == "identity":
            n["E5"] += 1
            src_tr = read_trace(src.namespace_dir / "traces" / f"{b.source_run_id}.jsonl")
            if sha256_hex(canonical_json(ctx)) != sha256_hex(
                canonical_json(receiver_context(src_tr, receiver))
            ):
                fails.append(f"E5 {b.branch_id}: identity context differs from E0")
        else:
            n["E4"] += 1
            idb = ident[(b.source_run_id, b.location)]
            id_ctx = receiver_context(
                read_trace(ns / "traces" / f"{idb.branch_id}.jsonl"), receiver
            )
            if canonical_json(ctx) == canonical_json(id_ctx):
                fails.append(f"E4 {b.branch_id}: receiver input identical to identity")
    report = {"checks": n, "failures": fails, "ok": not fails and len(status) == len(ex)}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "p4_mock_smoke_check.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report)[:2000])


if __name__ == "__main__":
    main()
