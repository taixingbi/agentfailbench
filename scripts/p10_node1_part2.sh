#!/usr/bin/env bash
# P10 gpu-node-1 queue part 2: M3 cross-verifier, then frozen 2x2 eval arms and single baselines.
set -uo pipefail
cd "$(dirname "$0")/.."
L=results/tables/p10
pf() { uv run python scripts/p7_run_sources.py -c configs/experiments/p10_qwen_b3.yaml --preflight-only > /dev/null || exit 3; }
step() { local n=$1; shift; pf; local t0; t0=$(date -u +%FT%TZ); "$@" > $L/step_$n.log 2>&1; local rc=$?
  echo "{\"node\":\"gpu-node-1\",\"step\":\"$n\",\"start\":\"$t0\",\"end\":\"$(date -u +%FT%TZ)\",\"rc\":$rc}" >> $L/node1_steps.jsonl; [ $rc -eq 0 ] || exit $rc; }
step m3_xverify uv run python scripts/p10_run_branches.py -c configs/p10/xverify_m3.yaml
for c in p10_eval_v_frozen p10_eval_pe_frozen p10_eval_both_frozen p10_single p10_strong_single; do
  step $c uv run python scripts/p7_run_sources.py -c configs/experiments/$c.yaml
done
echo done
