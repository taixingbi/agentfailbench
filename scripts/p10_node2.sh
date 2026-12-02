#!/usr/bin/env bash
# P10 gpu-node-2 (Mistral) queue, sequential:
#   1. M1 Mistral B3 on P8 split  2. Mistral independent single  3. M2 Mistral verifier on Qwen
#   candidates  4. replication sources (600)  5. replication dry run + plan-time budget check
#   6. replication branches. Each step: serving preflight; traffic-monitored session; stop on error.
# Requires AFB_MISTRAL_BASE_URL (env only).
set -uo pipefail
cd "$(dirname "$0")/.."
L=results/tables/p10
log() { echo "{\"node\":\"gpu-node-2\",\"step\":\"$1\",\"start\":\"$2\",\"end\":\"$(date -u +%FT%TZ)\",\"rc\":$3}" >> $L/node2_steps.jsonl; }
pf() { uv run python scripts/p7_run_sources.py -c configs/experiments/p10_mistral_qual.yaml --preflight-only > /dev/null || { echo "preflight failed"; exit 3; }; }
run() { local name=$1; shift; pf; local t0; t0=$(date -u +%FT%TZ); "$@" > "$L/step_$name.log" 2>&1; local rc=$?; log "$name" "$t0" $rc; [ $rc -eq 0 ] || { echo "step $name failed rc=$rc"; exit $rc; }; }
run m1_b3 uv run python scripts/p7_run_sources.py -c configs/experiments/p10_mistral_p8_b3.yaml
run m_single uv run python scripts/p7_run_sources.py -c configs/experiments/p10_mistral_p8_single.yaml
run m2_xverify uv run python scripts/p10_run_branches.py -c configs/p10/xverify_m2.yaml
run rep_sources uv run python scripts/p7_run_sources.py -c configs/experiments/p10_mistral_sources.yaml
run rep_audit_sources uv run multiagentfailbench audit -c configs/experiments/p10_mistral_sources.yaml
run rep_dry uv run multiagentfailbench experiment inject -c configs/injection/p10_mistral_v2.yaml --dry-run
CALLS=$(python3 -c "
import json,glob
d=json.load(open(glob.glob('results/raw/p10_mistral_v2/73c871e99035/dry_run.json')[0]))
print(d['expected_model_calls'])")
echo "{\"replication_plan_calls\":$CALLS}" >> $L/node2_steps.jsonl
if [ "$CALLS" -gt 19200 ]; then echo "plan-time budget exceeded ($CALLS)"; exit 4; fi
run rep_branches uv run multiagentfailbench experiment inject -c configs/injection/p10_mistral_v2.yaml
echo "node2 queue done"
