"""P8 runner for branches and signals (exploratory; D-054).

AFB_QWEN_BASE_URL=... uv run python scripts/p8_run.py branches [--mock] [--dry-run]
AFB_QWEN_BASE_URL=... uv run python scripts/p8_run.py signals [--mock]
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from multiagentfailbench.config import load_experiment
from multiagentfailbench.experiments.p8_branches import load_p8_branches, run_p8_branches
from multiagentfailbench.experiments.p8_signals import collect


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["branches", "signals"])
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    bk = "mock" if a.mock else None
    if a.what == "branches":
        p8, src, model = load_p8_branches(Path("configs/p8/p8_branches.yaml"), bk)
        print("namespace", p8.namespace_dir)
        rep = asyncio.run(run_p8_branches(p8, src, model, dry=a.dry_run))
    else:
        src = load_experiment(Path("configs/experiments/p8_b3.yaml"), bk)
        rep = asyncio.run(
            collect(
                src,
                name="p8_signals",
                condition="b3_planner_executor_verifier",
                reps=(0, 1),
                base_seed=20261207,
                backend="mock" if a.mock else "real",
            )
        )
    print(json.dumps(rep, indent=1, default=str))


if __name__ == "__main__":
    main()
