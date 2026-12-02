#!/usr/bin/env bash
# P8 GPU data collection, sequential, in plan priority order (docs/p8_plan.md §2):
#   1. B3 sources (R=4)  2. verifier signals  3. recovery/control branches
#   4. topology arms     5. strong single
# Each step: serving preflight, then a session with a traffic monitor that must end clean.
# A step is skipped (logged) if the remaining P8 call budget cannot cover its maximum calls.
# Requires AFB_QWEN_BASE_URL in the environment (never written to disk).
set -uo pipefail
cd "$(dirname "$0")/.."
LOG=results/tables/p8/gpu_steps.jsonl
mkdir -p results/tables/p8
CEIL=15000
used() { python3 - <<'PY'
import json, glob
n = 0
for f in glob.glob("results/tables/p8/gpu_steps.jsonl"):
    for ln in open(f):
        if ln.strip():
            n += json.loads(ln).get("calls", 0)
print(n)
PY
}
step() {  # name max_calls command...
  local name=$1 max=$2; shift 2
  local u; u=$(used)
  if [ $((u + max)) -gt $CEIL ]; then
    echo "{\"step\":\"$name\",\"status\":\"SKIPPED_BUDGET\",\"calls\":0,\"used_before\":$u}" >> $LOG
    return 0
  fi
  uv run python scripts/p7_run_sources.py -c configs/experiments/p8_b3.yaml --preflight-only || exit 3
  local t0; t0=$(date -u +%FT%TZ)
  "$@" > "results/tables/p8/step_$name.log" 2>&1
  local rc=$?
  local calls; calls=$(python3 scripts/p8_step_calls.py "$name")
  echo "{\"step\":\"$name\",\"start\":\"$t0\",\"end\":\"$(date -u +%FT%TZ)\",\"rc\":$rc,\"calls\":$calls,\"used_before\":$u}" >> $LOG
  if [ $rc -ne 0 ]; then echo "step $name failed (rc=$rc); stopping"; exit $rc; fi
}
step b3 2400 uv run python scripts/p7_run_sources.py -c configs/experiments/p8_b3.yaml
step signals 1200 uv run python scripts/p8_run.py signals
step branches 4800 uv run python scripts/p8_run.py branches
step topology 2400 uv run python scripts/p7_run_sources.py -c configs/experiments/p8_topology.yaml
step strong 400 uv run python scripts/p7_run_sources.py -c configs/experiments/p8_strong_single.yaml
echo "P8 GPU steps done"
