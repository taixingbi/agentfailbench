"""Run a P8-style branch config (P10: cross-model verification, recovery actions).

AFB_*_BASE_URL=... uv run python scripts/p10_run_branches.py -c CFG [--mock] [--dry-run]
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from multiagentfailbench.experiments.p8_branches import load_p8_branches, run_p8_branches


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", required=True)
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    p8, src, model = load_p8_branches(Path(a.config), "mock" if a.mock else None)
    print(json.dumps({"namespace": str(p8.namespace_dir), "model": model.model_id}))
    rep = asyncio.run(run_p8_branches(p8, src, model, dry=a.dry_run))
    print(json.dumps(rep, indent=1, default=str))


if __name__ == "__main__":
    main()
