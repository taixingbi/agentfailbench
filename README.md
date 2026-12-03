# MultiAgentFailBench

Research infrastructure for studying how localized failures propagate through multi-agent LLM workflows, and how recovery performs under fixed resource budgets.

**Status (2026-12-02):**
- **P0–P12 complete** (Gates G1–G12). P9: `docs/p9_final_report.md`; P10: `docs/p10_g10_report.md`.
- **Confirmatory study (P7, locally preregistered `main-study-v1`):** validated factual corruption of an inter-agent message lowers success vs a meaning-preserving placebo:
  - by .157 at executor→verifier;
  - by .070 at planner→executor (Holm-significant).
- **Exploratory study (P8):** verifier reliability, topology, budget-constrained selective recovery, risk prediction, placebo robustness.
- **P11 (complete, G11):** adaptive multi-tier verification did not beat adaptive self-consistency.
- **P12 (complete, G12):** five larger Bedrock verifiers select better but do not change that, and strong-model generation is at least as accurate per provider dollar (`docs/p12_final_report.md`).
- **Scope:** candidate generation by two local 7B models (Qwen2.5-7B-Instruct; Mistral-7B-Instruct-v0.3); P12 adds Bedrock verifiers and strong-model baselines (optional extra: `uv sync --extra bedrock`).
- See `docs/progress.md`, `PLAN.md` and `docs/p9_reproducibility.md`.

## Quickstart (offline, no GPU)

```bash
uv sync
make test        # 311 tests (Docker / pinned-data tests skip if unavailable)
make test-fast   # no Docker, no data
make data        # fetch pinned datasets (network) -> normalize -> sample (seed 42) -> splits
make validate-humaneval   # sandbox positive/negative controls
make dry-run   # plan the smoke experiment; makes no model calls
make smoke     # run the mock end-to-end experiment into results/raw/ (git-ignored)
make audit     # check namespace integrity
uv run multiagentfailbench doctor
```

For a real vLLM endpoint, copy `.env.example` to `.env` and export the `AFB_*_BASE_URL` variables. Never commit endpoint values.

| Document | Content |
|---|---|
| `docs/literature_review.md` | Verified related work, with verification levels |
| `docs/novelty_matrix.md` | Comparison against prior benchmarks |
| `docs/dataset_investigation.md` | Datasets, licenses, candidate pinned revisions |
| `docs/failure_taxonomy.md` | Fault operator design and MAST mapping |
| `docs/p1_design.md` | Infrastructure design for P1 |
| `docs/dataset_card.md` | Task sets, provenance, checksums, sampling, limitations |
| `docs/evaluator_protocol.md` | GSM8K / HumanEval / HotpotQA evaluation rules and validation |
| `docs/sandbox_security.md` | HumanEval Docker sandbox controls and evidence |
| `docs/failure_applicability_matrix.md` | Domain × fault feasibility |
| `docs/mast_analysis.md` | MAST observational statistics and operator mapping |
| `docs/p3_design.md` | Next phase: prompts, baselines B0–B3, E0 pilot |
| `paper/contributions.md` | P0 candidate contributions (historical) |
| `docs/p6_preregistration.md` | Local preregistration of the confirmatory study (frozen) |
| `docs/p7_results.md`, `docs/p7_g7_report.md` | Confirmatory results and Gate G7 |
| `docs/p8_*.md` | Exploratory reports (verifier, topology, recovery, risk, placebo, integrated) |
| `docs/p9_*.md`, `docs/paper_contributions.md` | Related work, statistics review, reproducibility, final report, contributions |
| `docs/rl_followup_design.md` | Follow-up proposal (design only) |
| `paper/multiagentfail_draft.md`, `paper/figures/` | Paper draft; generated figures and tables |
| `PLAN.md` | Reconstructed, versioned master plan |
| `docs/paper_portfolio.md`, `papers/portfolio.yaml` | Platform → paper portfolio (A–E): claim homes, evidence, status |
# multiagentfailbench
