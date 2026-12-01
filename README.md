# MultiAgentFailBench

Research infrastructure for studying how localized failures propagate through multi-agent LLM workflows, and how recovery performs under fixed resource budgets.

**Status:** P0–P2 are complete (Gates G1 and G2 passed). The research focus is budget-matched recovery evaluation (D-001). No model inference has been run yet. See `docs/progress.md`.

## Quickstart (offline, no GPU)

```bash
uv sync
make test        # 152 tests (22 need Docker / pinned data; they skip if unavailable)
make test-fast   # 130 tests, no Docker, no data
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
| `paper/contributions.md` | Candidate contributions and recommendation |
# multiagentfailbench
