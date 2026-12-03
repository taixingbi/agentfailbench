"""P11-B07 strong-verifier jobs under faults (frozen SV variant only; no model calls here).

inj : faulted A' (L1/L2 branch candidate as delivered) vs clean S1, where their keys differ.
l3  : clean escalating states (A vs S1 disagree); the SV sees the L2-mutated COPY of A
      (P0a / F2-S1 / F2-S2 delivered content) while the preserved A remains the selectable answer.

    uv run python scripts/p11_inj_sv_jobs.py --model qwen --kind inj --out FILE
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from multiagentfailbench.config import load_experiment

T = Path("results/tables/p11")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--kind", required=True, choices=["inj", "l3"])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    variant = json.loads((T / "frozen_thresholds.json").read_text())["models"][a.model][
        "frozen_sv_variant"
    ]
    rows = {
        (r["model"], r["task_id"]): r
        for r in json.loads((T / "p11_pool_records.json").read_text())["rows"]
    }
    inj = json.loads((T / f"inj_records_{a.model}_eval.json").read_text())["rows"]
    tasks = {
        t.task_id: t for t in load_experiment(Path("configs/experiments/p11_qwen_chain.yaml")).tasks
    }
    n = 0
    with open(a.out, "w") as f:
        if a.kind == "inj":
            for b in inj:
                r = rows.get((a.model, b["task_id"]))
                if r is None or r["S"][0] is None or b["a_view"] is None:
                    continue
                if b["a_key"] is not None and b["a_key"] == r["S"][0]["key"]:
                    continue
                f.write(
                    json.dumps(
                        {
                            "job_id": f"inj|{b['branch_id']}|{variant}",
                            "task_id": b["task_id"],
                            "task_input": tasks[b["task_id"]].input,
                            "variant": variant,
                            "a_view": b["a_view"],
                            "b_view": r["S"][0]["view"],
                            "meta": {"loc": b["loc"], "kind": b["kind"], "sev": b["sev"]},
                        },
                        sort_keys=True,
                    )
                    + "\n"
                )
                n += 1
        else:
            l2 = {
                (b["task_id"], b["kind"], b["sev"]): b
                for b in inj
                if b["loc"] == "L2" and b["kind"] in ("P0", "F2")
            }
            for (m, tid), r in rows.items():
                if m != a.model or r["split"] != "eval" or not r.get("A") or r["S"][0] is None:
                    continue
                if r["A"]["key"] is not None and r["A"]["key"] == r["S"][0]["key"]:
                    continue  # no escalation -> L3 not applicable
                for kind, sev in (("P0", "S0"), ("F2", "S1"), ("F2", "S2")):
                    b = l2.get((tid, kind, sev))
                    if b is None or b["a_view"] is None:
                        continue
                    cell = f"L3/{kind}/{sev}"
                    f.write(
                        json.dumps(
                            {
                                "job_id": f"l3|{tid}|{cell}|{variant}",
                                "task_id": tid,
                                "task_input": tasks[tid].input,
                                "variant": variant,
                                "a_view": b["a_view"],
                                "b_view": r["S"][0]["view"],
                                "meta": {"cell": cell},
                            },
                            sort_keys=True,
                        )
                        + "\n"
                    )
                    n += 1
    print(n, "jobs ->", a.out)


if __name__ == "__main__":
    main()
