#!/usr/bin/env bash
# P11-B10 finalize (CPU only, no model calls): final analysis, reports, figures, paper section,
# audits, integrity checks, checksums. Idempotent; reruns produce identical outputs.
set -euo pipefail
cd "$(dirname "$0")/.."
T=results/tables/p11
SCR=$(mktemp -d)

# 1. final analysis + byte-identical rerun
uv run --with scikit-learn python scripts/p11_analysis.py --stage eval --out $T/p11_analysis.json > $SCR/analysis.out
uv run --with scikit-learn python scripts/p11_analysis.py --stage eval --out $SCR/rerun.json > /dev/null
cmp -s $T/p11_analysis.json $SCR/rerun.json && RERUN=true || RERUN=false

# 2. block reports, figures, paper section
uv run python scripts/p11_reports.py --which b03,b04,b06,b07,b08,b09,ctrl,novelty
uv run --with matplotlib python scripts/p11_figures.py --out paper/figures/p11
uv run python scripts/p11_paper_section.py
uv run python scripts/p11_paper_section.py --check && PSEC=true || PSEC=false

# 3. P9/P10 paper claim check must still pass; its P10 output file must stay byte-identical
cp results/tables/p10/paper_claim_check.json $SCR/pcc.bak
uv run python scripts/p9_verify_paper.py > $SCR/p9check.out && P9=true || P9=false
if ! cmp -s results/tables/p10/paper_claim_check.json $SCR/pcc.bak; then
  cp $SCR/pcc.bak results/tables/p10/paper_claim_check.json; P9=false
fi

# 4. audits
uv run python scripts/p11_audit.py > $SCR/audit.out

# 5. integrity: historical checksums, digests, tags, tests, lint
P6=$(shasum -a 256 -c data/manifests/main_study_v1.sha256 2>/dev/null | grep -c ': OK$' || true)
P6N=$(wc -l < data/manifests/main_study_v1.sha256 | tr -d ' ')
c() { (cd results/tables/$1 && echo "$(shasum -a 256 -c ${1}_checksums.sha256 2>/dev/null | grep -c ': OK$')/$(wc -l < ${1}_checksums.sha256 | tr -d ' ')"); }
P7=$(c p7); P8=$(c p8); P10=$(c p10)
uv run python - <<'PY' > $T/historical_integrity.json
import importlib.util, json
spec = importlib.util.spec_from_file_location("b", "scripts/p6_build_freeze.py")
b = importlib.util.module_from_spec(spec); spec.loader.exec_module(b)
frozen = json.load(open("data/manifests/main_study_v1_historical_digests.json"))["namespaces"]
now = b.historical_digests()["namespaces"]
bad = [k for k, v in frozen.items() if now.get(k) != v]
print(json.dumps({"frozen_namespaces": len(frozen), "unchanged": len(frozen) - len(bad), "changed": bad}, indent=1))
PY
DIFF=$(git diff --name-only p10-g10-pass -- results/tables/p6 results/tables/p7 results/tables/p8 results/tables/p9 results/tables/p10 data/manifests/main_study_v1.json data/manifests/main_study_v1.sha256 configs/analysis | wc -l | tr -d ' ')
TAGS=$(git tag -l 'p*-g*-pass' | wc -l | tr -d ' ')
TESTS=$(make test 2>&1 | tail -1)
make lint > $SCR/lint.out 2>&1 && LINT=true || LINT=false

python3 - "$RERUN" "$PSEC" "$P9" "$P6/$P6N" "$P7" "$P8" "$P10" "$DIFF" "$TAGS" "$TESTS" "$LINT" <<'PY'
import json, sys
from pathlib import Path
rerun, psec, p9, p6, p7, p8, p10, diff, tags, tests, lint = sys.argv[1:]
h = json.load(open("results/tables/p11/historical_integrity.json"))
full = lambda s: s.split("/")[0] == s.split("/")[1]
deliv = [
    "docs/p11_protocol.md", "docs/p11_reference_architecture.md", "docs/p11_literature_review.md",
    "docs/p11_light_verifier_report.md", "docs/p11_strong_verifier_report.md", "docs/p11_pilot_report.md",
    "docs/p11_failure_injection_results.md", "docs/p11_matched_budget_comparison.md",
    "docs/p11_budget_analysis.md", "docs/p11_controller_feasibility.md", "docs/p11_novelty_update.md",
    "docs/p11_rl_followup_proposal.md", "paper/figures/p11/tables_p11.md",
]
figs = sorted(Path("paper/figures/p11").glob("p11_fig*.png"))
missing = [d for d in deliv if not Path(d).exists()]
out = {
    "analysis_rerun_identical": rerun == "true",
    "paper_section_check": psec == "true",
    "p9_paper_check": p9 == "true",
    "p6": p6, "p7": p7, "p8": p8, "p10": p10,
    "no_historical_diff": diff == "0",
    "tags_intact": int(tags) >= 10,
    "historical_ok": all(full(x) for x in (p6, p7, p8, p10)) and diff == "0" and not h["changed"] and int(tags) >= 10,
    "tests": tests, "tests_passed": "passed" in tests and "failed" not in tests,
    "lint": "clean" if lint == "true" else "FAILED", "lint_ok": lint == "true",
    "figures": len(figs), "deliverables_missing": missing,
    "deliverables_present": f"{len(deliv) - len(missing)}/{len(deliv)} reports, {len(figs)} figures",
    "deliverables_ok": not missing and len(figs) == 14,
}
Path("results/tables/p11/integrity_checks.json").write_text(json.dumps(out, indent=1) + "\n")
print(json.dumps(out, indent=1))
PY

# 6. G11 report, then checksum manifest over P11 tables (excluding the manifest itself)
uv run python scripts/p11_reports.py --which g11,final
( cd $T && find . -type f ! -name p11_checksums.sha256 ! -name '*.out' -print0 | sort -z | xargs -0 shasum -a 256 ) > $T/p11_checksums.sha256
( cd paper/figures/p11 && find . -type f -print0 | sort -z | xargs -0 shasum -a 256 ) > $T/p11_figure_checksums.sha256
echo "P11 finalize done"
