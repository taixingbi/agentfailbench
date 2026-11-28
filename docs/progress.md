# Progress Log

## P0 — Literature review and novelty investigation

```text
Phase: P0
Status: PASS (D-001 accepted 2026-11-27)

Objective:
  Verify related work, assess novelty, investigate datasets, recommend a
  defensible contribution, and design P1.

Completed work:
  - Environment inspection (Task 1).
  - Verified all 4 mandatory references plus 14 additional works (Task 2).
  - Novelty matrix over 12 dimensions (Task 3).
  - Dataset investigation with licenses and candidate pinned revisions (Task 4).
  - Comparison of directions A/B/C and a recommendation (Task 5).
  - P1 design (Task 6).
  - This report (Task 7).

Files created:
  docs/literature_review.md, docs/novelty_matrix.md, docs/failure_taxonomy.md,
  docs/dataset_investigation.md, docs/p1_design.md, docs/decisions.md,
  docs/progress.md, paper/contributions.md, paper/references.bib,
  README.md, CLAUDE.md

Commands executed (read-only):
  ls, git status, tool versions, docker info, sysctl, df;
  gh api repos/<10 repos>;
  HF dataset API (gsm8k, openai_humaneval, hotpot_qa, MAST-Data);
  curl of the AES PDF (plain HTTP; the HTTPS cert had expired) into the
  scratchpad, then pdftotext.

Tests passed / failed: n/a (no code in P0)

Evidence: verification tags in docs/literature_review.md

Git commit: none. The directory is not a git repository; git init was not
  performed without approval.

Resource usage: no GPU; no downloads into the repo; web reads only.
```

### Environment (Task 1)

| Item | Finding |
|---|---|
| Working dir | `/Users/h/Documents/paper/paper14-AgentFailBench/agentfailbench`. It was **empty** before P0, and is not a git repo |
| Host | Apple M4, 10 cores, 32 GB RAM, macOS (Darwin 25.6), arm64 |
| GPU | **No NVIDIA GPU on this host** (`nvidia-smi` absent). The 2×RTX 3090 were not found here and must be on another host |
| vLLM endpoints | **None configured** (no relevant env vars found) |
| Python | 3.11.14 (Homebrew) and 3.14.6 (default `python3`) |
| uv | 0.11.3 |
| Docker | Desktop 29.3.0, running, 10 CPUs / ~7.7 GB allocated |
| Disk | ~24 GB free (89% used) |

### Gate G0

| Criterion | Status |
|---|---|
| Key related papers investigated | ✅ MAST, MultiAgentBench, AES (full text), ErrPropBench-10 (full text), MAS-FIRE (partial full text), plus 13 more |
| Existing benchmark capabilities documented | ✅ `novelty_matrix.md` |
| Public datasets and licenses checked | ✅ GSM8K MIT, HumanEval MIT, HotpotQA CC BY-SA 4.0, MAST-Data CC-BY-4.0, MARBLE MIT |
| At least one plausible gap | ✅ Equal-budget, multi-resource recovery evaluation in MAS against a matched-compute baseline, with clean-task damage accounting |
| Novelty uncertainties documented | ✅ `contributions.md`, `literature_review.md` §4 |

**G0: PASS, conditional on adopting the revised contribution (D-001).**
The original framing (controlled failure injection as the headline) is substantially covered by MAS-FIRE, AES and ErrPropBench-10. Per the plan's stop rule, I recommend a revised research question rather than proceeding with the original one.

### What is verified
- All four mandatory references exist, and their metadata, DOIs/arXiv IDs and repos are correct as given in the plan.
- AES and ErrPropBench-10 were read in full.
- Repo licenses come from the GitHub API, and HF licenses and revisions from the HF API.
- MAST's 14 mode names come from the repo.

### What remains uncertain
- **Full texts not read:** MAST, MultiAgentBench, Huang et al., Who&When, CAR, EDGE, AgenTracer, Snowball, BAGEN, and the second half of MAS-FIRE and Self-Healing.
- **Field velocity:** the field moves weekly (ErrPropBench appeared 23 Nov 2026). Re-search at P6.
- **Self-Healing details:** whether its matched-budget sweep goes beyond attempt counts. That claim comes from the unverified summary part.
- **Effect sizes at 7B:** whether recovery effects are detectable above the noise floor, and whether GSM8K contamination creates ceiling effects. These can only be answered by the pilot.
- **GPU host:** location and availability of the RTX 3090 host and its vLLM version.

### Title
Not appropriate as-is: it foregrounds the most-covered contribution. See `paper/contributions.md` for alternatives.

### Open issues and blockers
1. **BLOCKER (P3+):** no GPU or vLLM endpoint is reachable from this host. A base URL is needed. Do not commit it.
2. Not a git repo. Recommend `git init` before P1.
3. Free disk space is low on this host.
4. HumanEval is blocked until the sandbox is validated in P2.
5. The master plan text is not saved in the repo. Recommend saving it as `PLAN.md`.

### Research risks
- Recovery gains may be null against matched-compute resampling. That is informative, but it changes the narrative.
- Rule-based operators trade realism for validity.
- With only 164 HumanEval problems, the main/pilot split uses 73% of the set.

### Next action (awaiting approval)
1. Confirm or revise D-001 (reframe to C) and the title.
2. Approve `git init` and implementation of P1 per `docs/p1_design.md`.
3. Provide GPU host / vLLM endpoint details when P3 approaches.

---

## P1 — Research infrastructure

```text
Phase: P1
Status: PASS (Gate G1)

Objective:
  Schemas, model clients, trace writer/reader with replay, strict configs,
  mock end-to-end execution, minimal CLI, offline test suite.

Completed work:
  - Schemas (Pydantic v2, frozen, extra=forbid): Task / Reference (separate
    files and types), Message (content hash verified on construction, derive()
    for mutations), TraceEvent, FaultSpec / InjectionResult, Usage with an
    explicit source label, UsageTotals (per-source; never mixed), RunResult.
  - Model clients:
    - OpenAICompatClient (httpx): timeout; error classification
      timeout / connection / http_4xx / http_5xx / context_length /
      malformed_response / empty_output; transport retries default 0
      (5xx and connection only, counted); usage = server_reported or
      unavailable (never estimated).
    - Deterministic MockClient with scripted failures.
  - Agents: role specs with versioned and hashed prompt templates (v0 =
    skeleton, not for research), visibility policy per master plan §8.3,
    strict JSON parsing.
  - ChainWorkflow:
    - Hard limits (calls, wall-clock deadline, tools, recovery).
    - Every exit path writes exactly one termination event, including
      infrastructure_error.
    - resume_from(): counterfactual-replay hook that reuses upstream
      messages verbatim, applies an optional transform on one edge, records
      fault_injected in the trace only, and runs downstream agents only.
  - Runner:
    - Deterministic run IDs and seeds; seeded shuffle of execution order.
    - Namespace = experiment / config_hash[:12].
    - Immutable manifest check; atomic, non-overwriting trace commit;
      resume skips completed runs.
    - Exclusive lock; a crash aborts the session cleanly.
    - Evaluation after termination, through ReferenceStore only.
  - Audit: manifest vs config, planned vs executed, trace integrity,
    duplicates, config hashes, terminal-state counts.
  - CLI: doctor [--probe], manifest validate, experiment run
    [--backend mock] [--dry-run] [--limit], experiment resume, audit.

Files created:
  pyproject.toml, uv.lock, .python-version, Makefile, .gitignore,
  .env.example, configs/models/{mock,qwen2.5-7b-vllm}.yaml,
  configs/experiments/smoke.yaml, src/agentfailbench/** ,
  tests/{unit,integration,research}/**, tests/fixtures/smoke/*

Commands executed:
  git init -b main; uv sync; uv run pytest; uv run ruff check / format;
  agentfailbench doctor | manifest validate | experiment run
  (--dry-run, mock) | audit

Tests passed: 73 / 73 (unit 44, integration + research 29), all offline.
  A socket guard fails any test that opens a connection.
Tests failed: 0
Lint: ruff check clean; ruff format clean.

Evidence:
  Smoke namespace results/raw/smoke/4a8be566086c:
    18/18 runs, all completed;
    exact_match success 12/18 (fixture_000002 fails by design: the mock
    answers "0");
    audit ok=true, complete=true.

Git commit: none yet (repo initialized; nothing committed; awaiting approval).

Resource usage: CPU only. No GPU, no model downloads.
  uv installed a managed CPython 3.11.15 into .venv.
```

### Gate G1

| Criterion | Status | Evidence |
|---|---|---|
| Schema validation works | ✅ | `tests/unit/test_schemas.py` |
| Mock model execution works | ✅ | `tests/integration/test_chain_mock.py`, smoke run |
| Trace serialization and replay work | ✅ | `tests/integration/test_replay.py` (identity replay reproduces downstream; a transform is recorded and the original is untouched) |
| Model errors correctly classified | ✅ | `tests/unit/test_openai_client.py` (7 kinds; retry semantics) |
| Invalid configurations fail explicitly | ✅ | `tests/unit/test_config.py` (10 invalid cases) |
| Unit tests pass | ✅ | 73/73 |
| No GPU required | ✅ | Whole suite runs offline on Apple M4 |

Research-validity tests that already pass, ahead of G3/G4:
- Agent-side packages never import `evaluators`/`experiments` (AST check).
- Reference canaries never reach any model request or stored agent context.
- Replay delivers mutations without injection labels.
- Paired branches share byte-identical upstream hashes.

### Known limitations (carried forward)
- Prompts are v0 skeletons. Research prompts come in P3.
- Replay is available as an API but not yet in the CLI (P5).
- Only the `exact_match` evaluator exists. Numeric / code / QA evaluators come in P2.
- `evaluation_results.parquet`, `metrics.json` and `checksums.sha256` are not produced yet (P2/P3).
- Raw model text in traces is not individually hashed (D-011).

### Next action (awaiting approval)
1. Commit P0+P1 (on `main` as the initial commit, or on a branch, as you prefer).
2. Start P2: pinned dataset download (GSM8K, HotpotQA, HumanEval) into
   `data/raw` (git-ignored); normalization; deterministic sampling (pilot 60 /
   main 300, seed 42); domain evaluators; HumanEval Docker sandbox and its
   validation tests.
