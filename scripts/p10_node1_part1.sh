#!/usr/bin/env bash
# P10 gpu-node-1 (Qwen) queue part 1: p10_qwen_b3 (R=4) then the three prompt-dev arms.
set -uo pipefail
cd "$(dirname "$0")/.."
L=results/tables/p10
for c in p10_qwen_b3 p10_dev_v_s1 p10_dev_pe_s1 p10_dev_both_s1; do
  uv run python scripts/p7_run_sources.py -c configs/experiments/$c.yaml --preflight-only > /dev/null || exit 3
  t0=$(date -u +%FT%TZ)
  uv run python scripts/p7_run_sources.py -c configs/experiments/$c.yaml > $L/step_$c.log 2>&1; rc=$?
  echo "{\"node\":\"gpu-node-1\",\"step\":\"$c\",\"start\":\"$t0\",\"end\":\"$(date -u +%FT%TZ)\",\"rc\":$rc}" >> $L/node1_steps.jsonl
  [ $rc -eq 0 ] || exit $rc
done
echo done
