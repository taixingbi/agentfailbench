#!/usr/bin/env bash
# P10 gpu-node-1 part 3 (pilot, Qwen): dev resample, recovery actions, logprob scores.
set -uo pipefail
cd "$(dirname "$0")/.."
L=results/tables/p10
pf() { uv run python scripts/p7_run_sources.py -c configs/experiments/p10_qwen_b3.yaml --preflight-only > /dev/null || exit 3; }
step() { local n=$1; shift; pf; local t0; t0=$(date -u +%FT%TZ); "$@" > $L/step_$n.log 2>&1; local rc=$?
  echo "{\"node\":\"gpu-node-1\",\"step\":\"$n\",\"start\":\"$t0\",\"end\":\"$(date -u +%FT%TZ)\",\"rc\":$rc}" >> $L/node1_steps.jsonl; [ $rc -eq 0 ] || exit $rc; }
step p10_single_dev uv run python scripts/p7_run_sources.py -c configs/experiments/p10_single_dev.yaml
step pilot_actions uv run python scripts/p10_run_branches.py -c configs/p10/pilot_actions.yaml
step pilot_signals uv run python scripts/p10_signals.py
echo done
