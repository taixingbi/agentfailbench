"""P11-B07 injection records (no model calls): per branch, the faulted candidate A' as delivered
downstream, the B4 (original chain verifier) outcome under the fault, and cell labels.

Labels (`kind`, `loc`, `sev`, `variant`) are ANALYSIS-ONLY; AMTV replay consumes only A' (key, view).

    uv run python scripts/p11_inj_records.py -c configs/p11/inj_qwen_eval.yaml --out FILE
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from multiagentfailbench.evaluators.answer_keys import answer_key_for
from multiagentfailbench.experiments.injection_v2 import load_injection_v2
from multiagentfailbench.experiments.metrics import _candidate_success, _success
from multiagentfailbench.experiments.runner import effective_results
from multiagentfailbench.tracing.reader import read_trace


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    inj, src, _ = load_injection_v2(Path(a.config))
    ns = inj.namespace_dir
    man = json.loads((ns / "injection_manifest.json").read_text())["branches"]
    st = {r.run_id: r for r in effective_results(ns)}
    tasks = {t.task_id: t for t in src.tasks}
    rows, na = [], 0
    for b in man:
        if b["status"] != "executable":
            na += 1
            continue
        r = st.get(b["branch_id"])
        if r is None:
            continue
        t = tasks[b["task_id"]]
        key = answer_key_for(t.evaluator_type)
        if b["location"] == "L1":
            tr = read_trace(ns / "traces" / f"{b['branch_id']}.jsonl")
            m = [x for x in tr.messages() if x.sender == "executor"]
            view = m[-1].content.model_dump(mode="json", exclude={"kind"}) if m else None
            ans = r.candidate_answer
            a_ok = _candidate_success(r)
        else:
            dc = b.get("delivered_content")
            if dc is None:  # identity at L2: the delivered message is the source candidate itself
                tr = read_trace(ns / "traces" / f"{b['branch_id']}.jsonl")
                m = [x for x in tr.messages() if x.sender == "executor"]
                view = m[-1].content.model_dump(mode="json", exclude={"kind"}) if m else None
            else:
                view = {k: v for k, v in dc.items() if k != "kind"}
            ans = None if view is None else view.get("answer")
            a_ok = _candidate_success(r)
        rows.append(
            {
                "branch_id": b["branch_id"],
                "task_id": b["task_id"],
                "domain": t.domain,
                "loc": b["location"],
                "kind": b["kind"],
                "sev": b["severity"],
                "variant": b["variant"],
                "a_view": view,
                "a_answer": ans,
                "a_key": None if ans is None else key(ans),
                "a_ok": a_ok,
                "b4_final": r.final_answer,
                "b4_ok": _success(r),
                "b4_decision": r.verifier_decision,
                "term": r.termination_reason,
                "calls": r.agent_calls,
                "in": r.usage.server_reported_input,
                "out": r.usage.server_reported_output,
            }
        )
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(
        json.dumps(
            {"config": a.config, "namespace": str(ns), "not_applicable": na, "rows": rows},
            sort_keys=True,
        )
        + "\n"
    )
    from collections import Counter

    print(
        len(rows),
        "branches;",
        na,
        "not applicable;",
        Counter((r["loc"], r["kind"], r["sev"]) for r in rows),
    )


if __name__ == "__main__":
    main()
