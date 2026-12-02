#!/usr/bin/env bash
# P10-B02 replication finalize (mirrors scripts/p7_finalize.sh): audits, frozen extractor, frozen plan.
# CPU only: no endpoint contact, no model calls (completeness from audits).
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=results/tables/p10/replication
mkdir -p "$OUT"
INJ=configs/injection/p10_mistral_v2.yaml
SRC=configs/experiments/p10_mistral_sources.yaml
uv run multiagentfailbench audit -c "$SRC" > "$OUT/audit_sources.json"
uv run multiagentfailbench experiment inject-audit -c "$INJ" > "$OUT/audit_injection.json"
uv run multiagentfailbench experiment output-format -c "$SRC" > "$OUT/output_format_sources.json"
uv run python scripts/p5_analysis.py -c "$INJ" --out "$OUT/records" > /dev/null
for f in p10_confirmatory p10_confirmatory.rerun; do
  uv run python scripts/p6_confirmatory_analysis.py --records "$OUT/records/p5_analysis.json" \
    --plan configs/analysis/main_study_v1_analysis_plan.json --out "$OUT/$f.json" \
    --label "CROSS-MODEL REPLICATION (P10): frozen main-study-v1 plan applied unchanged to Mistral-7B-Instruct-v0.3, namespace 73c871e99035" > /dev/null
done
cmp "$OUT/p10_confirmatory.json" "$OUT/p10_confirmatory.rerun.json" && rm "$OUT/p10_confirmatory.rerun.json"
uv run python scripts/p10_replication.py --out results/tables/p10/p10_replication.json
echo "replication finalize done"
