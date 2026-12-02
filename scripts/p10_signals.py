"""P10-B06 pilot signals: Qwen logprob P(correct) of candidate and final on p10_qwen_b3 reps 0-1.

AFB_QWEN_BASE_URL=... uv run python scripts/p10_signals.py
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from multiagentfailbench.config import load_experiment
from multiagentfailbench.experiments.p8_signals import collect

src = load_experiment(Path("configs/experiments/p10_qwen_b3.yaml"))
rep = asyncio.run(
    collect(
        src,
        name="p10_signals",
        condition="b3_planner_executor_verifier",
        reps=(0, 1),
        base_seed=20261217,
        kinds=("score_cand", "score_final"),
    )
)
print(json.dumps(rep, indent=1, default=str))
