"""P12-B04 strong-model generation runner (D-079).

The frozen P6 package checksums `experiments/runner.py`, so the Bedrock backend is not wired into
`build_client`. This wrapper injects it through the runner's existing `client_factory` hook; every
other step (planning, traces, evaluators, resume, namespaces) is the unchanged experiment runner.

    AFB_BEDROCK_LEDGER=results/tables/p12/ledger_gen_<model>.jsonl \
      uv run --extra bedrock python scripts/p12_gen_run.py -c configs/experiments/p12_<model>_gen.yaml [--limit N]
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from multiagentfailbench.config import load_experiment
from multiagentfailbench.experiments.runner import build_client, run_experiment
from multiagentfailbench.models.bedrock_client import build_bedrock_client


def factory(model):
    return (
        build_bedrock_client(model) if model.backend == "bedrock_converse" else build_client(model)
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", required=True)
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    exp = load_experiment(Path(a.config))
    summary = asyncio.run(run_experiment(exp, client_factory=factory, limit=a.limit))
    print(
        json.dumps(
            summary.model_dump(mode="json") if hasattr(summary, "model_dump") else str(summary),
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
