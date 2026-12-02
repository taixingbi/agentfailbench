#!/usr/bin/env bash
# P7-B06/B07: integrity audit, completeness, frozen record extraction and frozen confirmatory
# analysis, then checksums of all P7 outputs. Requires AFB_QWEN_BASE_URL only for the no-op
# resume check (which must execute 0 branches and make 0 calls).
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=results/tables/p7
mkdir -p "$OUT"
INJ=configs/injection/main_study_v1.yaml
SRC=configs/experiments/main_study_v1_sources.yaml

uv run multiagentfailbench audit -c "$SRC" > "$OUT/audit_sources.json"
uv run multiagentfailbench experiment inject-audit -c "$INJ" > "$OUT/audit_injection.json"
uv run multiagentfailbench experiment inject -c "$INJ" --dry-run > "$OUT/dry_run_after.json"
# Frozen record extractor (sha256-pinned in the P6 package), then the frozen analysis plan.
uv run python scripts/p5_analysis.py -c "$INJ" --out "$OUT/records" > /dev/null
uv run python scripts/p6_confirmatory_analysis.py \
  --records "$OUT/records/p5_analysis.json" \
  --plan configs/analysis/main_study_v1_analysis_plan.json \
  --out "$OUT/p7_confirmatory.json" \
  --label "CONFIRMATORY: main-study-v1 (P7), frozen plan, namespace 6f6e9164d761"
# Reproducibility: second run must be byte-identical.
uv run python scripts/p6_confirmatory_analysis.py \
  --records "$OUT/records/p5_analysis.json" \
  --plan configs/analysis/main_study_v1_analysis_plan.json \
  --out "$OUT/p7_confirmatory.rerun.json" \
  --label "CONFIRMATORY: main-study-v1 (P7), frozen plan, namespace 6f6e9164d761" > /dev/null
cmp "$OUT/p7_confirmatory.json" "$OUT/p7_confirmatory.rerun.json" && rm "$OUT/p7_confirmatory.rerun.json"
# Frozen-package integrity after execution.
shasum -a 256 -c data/manifests/main_study_v1.sha256 > "$OUT/frozen_package_check.txt"
uv run python - <<'PY' > "$OUT/historical_integrity.json"
import importlib.util, json
spec = importlib.util.spec_from_file_location("b", "scripts/p6_build_freeze.py")
b = importlib.util.module_from_spec(spec); spec.loader.exec_module(b)
frozen = json.load(open("data/manifests/main_study_v1_historical_digests.json"))["namespaces"]
now = b.historical_digests()["namespaces"]
bad = [k for k, v in frozen.items() if now.get(k) != v]
print(json.dumps({"frozen_namespaces": len(frozen), "unchanged": len(frozen) - len(bad),
                  "changed": bad, "new_namespaces": sorted(set(now) - set(frozen))}, indent=1))
assert not bad, bad
PY
( cd "$OUT" && find . -type f ! -name 'p7_checksums.sha256' -print0 | sort -z | xargs -0 shasum -a 256 ) > "$OUT/p7_checksums.sha256"
echo "P7 finalize done"
