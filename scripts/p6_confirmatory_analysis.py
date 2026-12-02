"""Run the frozen confirmatory analysis plan on branch records (P6; docs/p6_preregistration.md §9).

    uv run python scripts/p6_confirmatory_analysis.py \
        --records <p5_analysis.py output .json> \
        --plan configs/analysis/main_study_v1_analysis_plan.json --out <file.json> [--label LABEL]

Applied to development or mock records, the output is labelled with --label and is **not**
confirmatory. Never calls a model; reads no references or traces.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from multiagentfailbench.canonical import file_sha256
from multiagentfailbench.experiments.confirmatory import run_plan


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--label", required=True)
    a = ap.parse_args()
    data = json.loads(Path(a.records).read_text())
    records = data["branches"] if isinstance(data, dict) else data
    plan = json.loads(Path(a.plan).read_text())
    report = run_plan(records, plan)
    report["label"] = a.label
    report["inputs"] = {
        "records": a.records,
        "records_sha256": file_sha256(Path(a.records)),
        "plan": a.plan,
        "plan_sha256": file_sha256(Path(a.plan)),
        "source_config_hash": data.get("config_hash") if isinstance(data, dict) else None,
    }
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    p = report["primary"]
    print(
        json.dumps(
            {
                k: {
                    "estimate": v["primary_fault_vs_placebo"]["estimate"],
                    "ci95": v["primary_fault_vs_placebo"]["ci95"],
                    "tasks": v["primary_fault_vs_placebo"]["tasks"],
                    "holm_p": v.get("holm_adjusted_p"),
                }
                for k, v in p.items()
            },
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
