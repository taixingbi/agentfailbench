# Gate G6 report: protocol preparation and research freeze (`main-study-v1`)

Date: 2026-12-02 (UTC). **Decision: G6 PASS.**

**Scope:** P6 protocol preparation and freeze only, as authorized ("P5 Review and P6 Research Freeze Authorization").
- No model inference of any kind.
- No GPU use and no serving changes.
- No main-candidate source runs or fault experiments; they move to P7.
- Nothing pushed.

## 1. G5 verification (P6-B01)

| Item | Evidence | Status |
|---|---|---|
| Formal G5 criteria | `p5_g5_report.md`: G5.1–G5.14 PASS; tag `p5-g5-pass` (annotated, local) on `def7d46`; working tree clean at start | Verified |
| Tests | **301 passed, 0 skipped**. Docker **14/14**. Lint clean | Verified |
| Historical namespaces | Audits ok: E0 `99487b39ef44`; P4 `bb5390a49a69` / `70ae8cfec04e`; P5 `72c4cc3a84ba` / `917127dbebd9`. All 3,759 raw files byte-identical before and after the audits. Re-written `audit_report.json` content identical for all 13 namespaces | Verified |
| Pilot branch counts | P5 real and mock 605/605 traces and statuses (720 planned, 115 not applicable). P4 145/145 each | Verified |
| Interrupted-run recovery and traffic monitor | `sessions.jsonl`: resume session Δ 956 = own calls, 16 samples, 0 unexplained; no-op session Δ 0. The interrupted session has its start-up sample only (documented gap, D-043) | Verified, gap stands |
| No main-candidate execution | No `main_*` namespace, and no main task ID in any trace or status file | Verified |

**Environment note (not a G5 defect):** `make test` cannot spawn `pytest`. The `.venv` entry-point shebangs still point to the pre-rename path (`paper14-AgentFailBench/agentfailbench`). All test runs here used the equivalent `uv run python -m pytest`. `uv sync --reinstall` would fix it; it was not run, to leave the local environment unchanged.

## 2. G6 acceptance criteria (authorization §11)

| # | Criterion | Evidence | Status |
|---|---|---|---|
| G6.1 | No main-candidate model outcomes observed | `freeze_validation.json`: `no_main_study_namespace`, `no_main_task_id_in_any_result_trace_or_status`, `no_frozen_namespace_created`, `no_execution_approval_records` | **PASS** |
| G6.2 | All manifest hashes reproducible | `p6_build_freeze.py --check` byte-identical. 37 package checksums verify. Frozen config hashes reproduce: sources `810042c8494d`, injection `6f6e9164d761` / mock `c87d4382d3c0` | **PASS** |
| G6.3 | Task selection independent of model outcomes | 200 IDs = P5 candidate = P2 main-candidate sampling (seed 42, `outcome_independent`). No pilot overlap; 100 GSM8K + 100 HotpotQA | **PASS** |
| G6.4 | Primary hypotheses explicit | Preregistration §5: fields, severity, matched clean and placebo, outcome, direction, population, test and multiplicity. Analysis plan H1/H2 fully specified | **PASS** |
| G6.5 | Applicability criteria frozen | Grid = protocol v2 default. Protocol, operators, validators and the propagation classifier are byte-identical to `p5-g5-pass` | **PASS** |
| G6.6 | Statistical analyses reproducible | `run_plan` deterministic. The dev application and the power outputs reproduce byte-identically. 8 new unit tests | **PASS** |
| G6.7 | Resource accounting consistent | Per-cell sums = totals. Total = sources + branches (no double count). Ceiling 21,000 = 600 × 3 + 600 × 32. Stop threshold below the ceiling | **PASS** |
| G6.8 | Historical results unchanged | Raw files byte-identical to B01 (3,759 files). Per-namespace digests frozen. E0, P4 and P5 hashes reproduce and resolve to existing namespaces. P5 candidate files byte-identical to `p5-g5-pass` | **PASS** |
| G6.9 | Freeze does not authorize execution | Frozen configs are non-draft but `requires_execution_approval`. Real sources and injection are refused with D-049, and no namespace is created. Dry run reports `real_model_execution_authorized: false` | **PASS** |
| G6.10 | Regression | `pytest` **309 passed**, 0 skipped. Docker **14/14**. `ruff check` and `ruff format --check` clean | **PASS** |
| G6.11 | No external-preregistration claim | Preregistration header states local-only | **PASS** |

`scripts/p6_validate_freeze.py`: **35/35 checks**.

## 3. Deliverables

| Deliverable | File |
|---|---|
| Literature update | `docs/p6_literature_update.md` |
| Novelty review | `docs/p6_novelty_review.md` |
| Preregistration (local, v1.0) | `docs/p6_preregistration.md` |
| Power analysis | `docs/p6_power_analysis.md`, `results/tables/p6/p6_power.json` |
| Frozen manifest | `data/manifests/main_study_v1.json` (+ `_task_subset.json`, `_historical_digests.json`) |
| Checksums | `data/manifests/main_study_v1.sha256` (37 files) |
| Analysis configuration and code | `configs/analysis/main_study_v1_analysis_plan.json`, `experiments/confirmatory.py`, `scripts/p6_confirmatory_analysis.py` |
| Frozen configs | `configs/experiments/main_study_v1_sources.yaml`, `configs/injection/main_study_v1.yaml` |
| Execution gate | `experiments/runner.py::require_execution_approval` (D-049) |
| Validation | `scripts/p6_build_freeze.py`, `scripts/p6_validate_freeze.py`, `results/tables/p6/freeze_validation.json` |

## 4. Key research decisions (details in decisions D-045 to D-050)

- **Primary hypotheses** (Holm over 2):
  - **H1:** F2 at L2, executor→verifier.
  - **H2:** F2 at L1, planner→executor, full context.
  - **Estimand:** task mean of (placebo-arm success − fault success), with a direct paired contrast. Clean-vs-fault and clean-vs-placebo are reported separately, and placebo disagreement is never subtracted.
- **Interpretation to confirm:** the authorization called both primaries "executor-to-verifier". The freeze keeps D-044's H1 (L2) and H2 (L1). If two L2 hypotheses were intended, issue v1.1 before P7 execution.
- **F1:** the key secondary is the context interaction, with restriction-induced and injection-induced degradation reported separately.
- **MDE (80%, Holm worst case):** ≈ .07–.12. Δ = .05 is not reliably detectable.
- **Novelty:** paired MAS message injection with clustered bootstrap, sign-flip tests and Holm is established (2610.15459). So is upstream override of correct answers (2609.36855). The candidate gaps are the placebo reference arm, validated typed corruption, the within-chain location contrast, and (future) MAS budget-constrained recovery.

## 5. Remaining limitations

- The literature was read through retrieval agents. Several papers were only partly verbatim, and there is open reading debt (`p6_literature_update.md` §4). The MAST and MultiAgentBench venues are unconfirmed on arXiv.
- The σ_T inputs come from 9–11 dev tasks, so the power bounds are approximate.
- Text-based propagation evidence may miss paraphrased propagation. HumanEval has no fault coverage.
- Serving identity (server started 2026-11-21) must be re-verified at P7 preflight. The freeze pins the configuration, not the running process.

## 6. Decision

All G6 criteria pass. Local commit and annotated tag `p6-g6-pass`. **Not pushed.** P7 has not been started, no approval record exists, and no main-study inference has been run.
