#!/usr/bin/env bash
# P10 gpu-node-2 part 2 (pilot, Mistral): independent solve on P10 split, verifier on Qwen candidates.
set -uo pipefail
cd "$(dirname "$0")/.."
L=results/tables/p10
pf() { uv run python scripts/p7_run_sources.py -c configs/experiments/p10_mistral_qual.yaml --preflight-only > /dev/null || exit 3; }
step() { local n=$1; shift; pf; local t0; t0=$(date -u +%FT%TZ); "$@" > $L/step_$n.log 2>&1; local rc=$?
  echo "{\"node\":\"gpu-node-2\",\"step\":\"$n\",\"start\":\"$t0\",\"end\":\"$(date -u +%FT%TZ)\",\"rc\":$rc}" >> $L/node2_steps.jsonl; [ $rc -eq 0 ] || exit $rc; }
step pilot_mistral_single uv run python scripts/p7_run_sources.py -c configs/experiments/p10_mistral_p10_single.yaml
step pilot_xverify uv run python scripts/p10_run_branches.py -c configs/p10/pilot_xverify.yaml
echo done
