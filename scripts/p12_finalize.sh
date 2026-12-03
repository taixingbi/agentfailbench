#!/usr/bin/env bash
# P12-B07 finalize (CPU only, no model calls): analysis + byte-identical rerun, figures, reports,
# paper blocks, audits, integrity checks, G12 report, checksums. Idempotent.
set -euo pipefail
cd "$(dirname "$0")/.."
T=results/tables/p12
SCR=$(mktemp -d)

# 1. final analysis + byte-identical rerun
uv run python scripts/p12_analysis.py --stage eval --out $T/p12_analysis.json > $SCR/analysis.out
uv run python scripts/p12_analysis.py --stage eval --out $SCR/rerun.json > /dev/null
cmp -s $T/p12_analysis.json $SCR/rerun.json && RERUN=true || RERUN=false

# 2. figures, reports, paper blocks
uv run --with matplotlib python scripts/p12_figures.py --out paper/figures/p12 > /dev/null
uv run python scripts/p12_reports.py --which qual,scaling,inj,cost,final > /dev/null
uv run python scripts/p12_paper_section.py > /dev/null
uv run python scripts/p12_paper_section.py --check > /dev/null && PSEC=true || PSEC=false
uv run python scripts/p11_paper_section.py --check > /dev/null && P11SEC=true || P11SEC=false

# 3. P9/P10 paper claim check must still pass; its P10 output file must stay byte-identical
cp results/tables/p10/paper_claim_check.json $SCR/pcc.bak
uv run python scripts/p9_verify_paper.py > $SCR/p9check.out 2>&1 && P9=true || P9=false
if ! cmp -s results/tables/p10/paper_claim_check.json $SCR/pcc.bak; then
  cp $SCR/pcc.bak results/tables/p10/paper_claim_check.json; P9=false
fi

# 4. audit (Bedrock jobs, ledgers, generation namespaces, local traffic, secrets, history)
uv run --extra bedrock python scripts/p12_audit.py > $SCR/audit.out

# 5. tests and lint
TESTS=$(make test 2>&1 | tail -1)
make lint > $SCR/lint.out 2>&1 && LINT=true || LINT=false

python3 - "$RERUN" "$PSEC" "$P11SEC" "$P9" "$TESTS" "$LINT" <<'PY'
import json, sys
from pathlib import Path
rerun, psec, p11sec, p9, tests, lint = sys.argv[1:]
aud = json.load(open("results/tables/p12/p12_audit.json"))
deliv = [
    "docs/p12_protocol.md", "docs/p12_bedrock_preflight.md", "docs/p12_cost_estimate.md",
    "docs/p12_verifier_qualification.md", "docs/p12_scaling_results.md",
    "docs/p12_failure_injection_results.md", "docs/p12_cost_analysis.md",
    "docs/p12_final_report.md", "paper/figures/p12/tables_p12.md", "paper/figures/p12/values_p12.json",
]
figs = sorted(Path("paper/figures/p12").glob("p12_fig*.png"))
missing = [d for d in deliv if not Path(d).exists()]
out = {
    "analysis_rerun_identical": rerun == "true",
    "p12_paper_blocks_check": psec == "true",
    "p11_paper_section_check": p11sec == "true",
    "p9_paper_check": p9 == "true",
    "audit_ok": aud["ok"],
    "historical_ok": aud["historical"]["ok"],
    "tests": tests, "tests_passed": "passed" in tests and "failed" not in tests and "error" not in tests,
    "lint": "clean" if lint == "true" else "FAILED", "lint_ok": lint == "true",
    "figures": len(figs), "deliverables_missing": missing,
    "deliverables_present": f"{len(deliv) - len(missing)}/{len(deliv)} reports/tables, {len(figs)} figures",
}
out["all_ok"] = all([
    out["analysis_rerun_identical"], out["p12_paper_blocks_check"], out["p11_paper_section_check"],
    out["p9_paper_check"], out["audit_ok"], out["tests_passed"], out["lint_ok"], not missing, len(figs) == 10,
])
Path("results/tables/p12/integrity_checks.json").write_text(json.dumps(out, indent=1) + "\n")
print(json.dumps(out, indent=1))
PY

# 6. G12 report, then checksum manifests (P12 tables excluding the manifest; figures)
uv run python scripts/p12_reports.py --which g12 > /dev/null
( cd $T && git ls-files --others --cached --exclude-standard . | grep -v '^p12_checksums.sha256$' | grep -v '^p12_figure_checksums.sha256$' | sort | xargs shasum -a 256 ) > $T/p12_checksums.sha256
( cd paper/figures/p12 && find . -type f -print0 | sort -z | xargs -0 shasum -a 256 ) > $T/p12_figure_checksums.sha256
echo "P12 finalize done"
