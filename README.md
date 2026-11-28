# AgentFailBench

Research infrastructure for studying how localized failures propagate through multi-agent LLM workflows, and how recovery performs under fixed resource budgets.

**Status:** P0 and P1 are complete (Gate G1 passed). The research focus is budget-matched recovery evaluation (decision D-001). See `docs/progress.md`.

## Quickstart (offline, no GPU)

```bash
uv sync
make test      # 73 offline tests
make dry-run   # plan the smoke experiment; makes no model calls
make smoke     # run the mock end-to-end experiment into results/raw/ (git-ignored)
make audit     # check namespace integrity
uv run agentfailbench doctor
```

For a real vLLM endpoint, copy `.env.example` to `.env` and export the `AFB_*_BASE_URL` variables. Never commit endpoint values.

| Document | Content |
|---|---|
| `docs/literature_review.md` | Verified related work, with verification levels |
| `docs/novelty_matrix.md` | Comparison against prior benchmarks |
| `docs/dataset_investigation.md` | Datasets, licenses, candidate pinned revisions |
| `docs/failure_taxonomy.md` | Fault operator design and MAST mapping |
| `docs/p1_design.md` | Infrastructure design for P1 |
| `paper/contributions.md` | Candidate contributions and recommendation |
