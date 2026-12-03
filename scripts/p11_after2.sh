#!/usr/bin/env bash
# Wait (detached) until <node>'s previous queue wrote {"queue":"done"} at least <n> times, then run a
# new p11_queue.sh with the given items. Persisted; survives session restarts.
set -uo pipefail
cd "$(dirname "$0")/.."
NODE=$1; WANT=$2; shift 2
F=results/tables/p11/${NODE}_steps.jsonl
while true; do
  n=$(grep -c '"queue":"done"' "$F" 2>/dev/null || echo 0)
  [ "$n" -ge "$WANT" ] && break
  if grep -q '"rc":[1-9]' "$F" 2>/dev/null; then echo "previous queue failed; not continuing"; exit 9; fi
  sleep 20
done
exec ./scripts/p11_queue2.sh "$NODE" "$@"
