"""P10-B04 prompt-study records (no model calls). Arms present on disk are included.

dev  : p10_prompt_dev (40 tasks, R=1): b3_original (p10_qwen_b3 rep 0) vs p10_dev_{v,pe,both}_<rev>
eval : p10_eval (100 tasks, R=2): b3_original (p10_qwen_b3 reps 0-1), p10_eval_{v,pe,both}_<rev>,
       single (p10_single), strong_single (p10_strong_single)

    uv run python scripts/p10_prompt_records.py --rev s1 --out results/tables/p10/p10_prompt_records.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from multiagentfailbench.config import load_experiment
from multiagentfailbench.experiments.metrics import _candidate_success, _success
from multiagentfailbench.experiments.runner import effective_results


def rows_for(cfg: str, arm: str, split: str, keep, reps) -> list[dict]:
    p = Path(cfg)
    if not p.exists():
        return []
    e = load_experiment(p)
    if not (e.namespace_dir / "run_status.jsonl").exists():
        return []
    out = []
    for r in effective_results(e.namespace_dir):
        if r.task_id not in keep or r.repetition not in reps:
            continue
        b3 = r.condition_id.startswith("b3")
        out.append(
            {
                "arm": arm,
                "split": split,
                "task_id": r.task_id,
                "rep": r.repetition,
                "ok": _success(r),
                "cand_ok": _candidate_success(r) if b3 else None,
                "decision": r.verifier_decision,
                "term": r.termination_reason,
                "tok": r.usage.server_reported_input + r.usage.server_reported_output,
            }
        )
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rev", default="frozen")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    dev = set(
        json.loads(Path("data/manifests/p10_prompt_dev.json").read_text())["subsets"]["prompt_dev"]
    )
    ev = set(json.loads(Path("data/manifests/p10_split.json").read_text())["subsets"]["p10_eval"])
    rows = rows_for("configs/experiments/p10_qwen_b3.yaml", "b3_original", "dev", dev, {0})
    for tag in ("v", "pe", "both"):
        for rv in ("s1", "s2"):
            rows += rows_for(
                f"configs/experiments/p10_dev_{tag}_{rv}.yaml", f"b3_{tag}_{rv}", "dev", dev, {0}
            )
    rows += rows_for("configs/experiments/p10_qwen_b3.yaml", "b3_original", "eval", ev, {0, 1})
    for tag in ("v", "pe", "both"):
        rows += rows_for(
            f"configs/experiments/p10_eval_{tag}_frozen.yaml", f"b3_{tag}", "eval", ev, {0, 1}
        )
    rows += rows_for("configs/experiments/p10_single.yaml", "single", "eval", ev, {0, 1})
    rows += rows_for(
        "configs/experiments/p10_strong_single.yaml", "strong_single", "eval", ev, {0, 1}
    )
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(
        json.dumps({"rev": a.rev, "rows": rows}, indent=1, sort_keys=True) + "\n"
    )
    from collections import Counter

    print(Counter((r["split"], r["arm"]) for r in rows))


if __name__ == "__main__":
    main()
