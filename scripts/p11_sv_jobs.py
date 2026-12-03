"""Build strong-verifier jobs from P11 pool records (no model calls).

Pairs (only where answer keys DIFFER, i.e. where AMTV would escalate):
  sep  = (A, S1)   separate planner->executor architecture
  comb = (S1, S2)  combined planner/executor (single-agent) architecture
For candidate model `--cand` verified by `--sv` (same = homogeneous; different = heterogeneous).

    uv run python scripts/p11_sv_jobs.py --cand qwen --sv qwen --variants SV1,SV2,SV3 --out JOBS.jsonl
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from multiagentfailbench.config import load_experiment


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", default="results/tables/p11/p11_pool_records.json")
    ap.add_argument("--cand", required=True)
    ap.add_argument("--sv", required=True)
    ap.add_argument("--variants", required=True)
    ap.add_argument("--splits", default="dev,eval")
    ap.add_argument("--pairs", default="sep,comb")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rows = json.loads(Path(a.records).read_text())["rows"]
    tasks = {
        t.task_id: t for t in load_experiment(Path("configs/experiments/p11_qwen_chain.yaml")).tasks
    }
    n = 0
    with open(a.out, "w") as f:
        for r in rows:
            if r["model"] != a.cand or r["split"] not in a.splits.split(","):
                continue
            S = r["S"]
            pairs = {}
            if "sep" in a.pairs and r.get("A") and S[0]:
                pairs["sep"] = (r["A"], S[0])
            if "comb" in a.pairs and S[0] and S[1]:
                pairs["comb"] = (S[0], S[1])
            for pt, (x, y) in pairs.items():
                if x["key"] is not None and x["key"] == y["key"]:
                    continue  # agreement: AMTV never escalates
                if x["view"] is None or y["view"] is None:
                    continue
                for v in a.variants.split(","):
                    f.write(
                        json.dumps(
                            {
                                "job_id": f"{a.sv}|{a.cand}|{pt}|{r['task_id']}|{v}",
                                "task_id": r["task_id"],
                                "task_input": tasks[r["task_id"]].input,
                                "variant": v,
                                "a_view": x["view"],
                                "b_view": y["view"],
                                "meta": {
                                    "cand": a.cand,
                                    "sv": a.sv,
                                    "pair": pt,
                                    "split": r["split"],
                                },
                            },
                            sort_keys=True,
                        )
                        + "\n"
                    )
                    n += 1
    print(n, "jobs ->", a.out)


if __name__ == "__main__":
    main()
