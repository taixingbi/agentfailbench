#!/usr/bin/env bash
# P11 sequential GPU queue for one node, fully detached (survives session restarts).
# usage: p11_queue.sh <node-label> <preflight-config> <kind:target> ...
#   kind=src  -> scripts/p7_run_sources.py -c configs/experiments/<target>.yaml
#   kind=br   -> scripts/p10_run_branches.py -c <target>
#   kind=cmd  -> arbitrary command string (quoted)
# Every step: serving preflight, traffic-monitored session, persisted step record; stop on error.
set -uo pipefail
cd "$(dirname "$0")/.."
NODE=$1; PF=$2; shift 2
L=results/tables/p11
mkdir -p $L
for item in "$@"; do
  kind=${item%%:*}; tgt=${item#*:}
  case $kind in cmd) name="cmd_$(printf %s "$tgt" | shasum | cut -c1-8)";; *) name=$(basename "$tgt" .yaml);; esac
  uv run python scripts/p7_run_sources.py -c configs/experiments/$PF.yaml --preflight-only > /dev/null \
    || { echo "{\"node\":\"$NODE\",\"step\":\"$name\",\"rc\":3,\"error\":\"preflight\"}" >> $L/${NODE}_steps.jsonl; exit 3; }
  t0=$(date -u +%FT%TZ)
  case $kind in
    src) uv run python scripts/p7_run_sources.py -c configs/experiments/$tgt.yaml > $L/step_$name.log 2>&1 ;;
    br)  uv run python scripts/p10_run_branches.py -c $tgt > $L/step_$name.log 2>&1 ;;
    cmd) bash -c "$tgt" > $L/step_$name.log 2>&1 ;;
  esac
  rc=$?
  echo "{\"node\":\"$NODE\",\"step\":\"$name\",\"kind\":\"$kind\",\"start\":\"$t0\",\"end\":\"$(date -u +%FT%TZ)\",\"rc\":$rc}" >> $L/${NODE}_steps.jsonl
  [ $rc -eq 0 ] || exit $rc
done
echo "{\"node\":\"$NODE\",\"queue\":\"done\",\"end\":\"$(date -u +%FT%TZ)\"}" >> $L/${NODE}_steps.jsonl
