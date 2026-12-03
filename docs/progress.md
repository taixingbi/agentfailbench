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
  configs/experiments/smoke.yaml, src/multiagentfailbench/** ,
  tests/{unit,integration,research}/**, tests/fixtures/smoke/*

Commands executed:
  git init -b main; uv sync; uv run pytest; uv run ruff check / format;
  multiagentfailbench doctor | manifest validate | experiment run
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

---

## P1 → commit

```text
Commit: da7c294 "feat: establish MultiAgentFailBench research infrastructure and offline validation"
Tag:    p1-g1-pass (annotated, local). Not pushed.
Pre-commit review:
  - diff of 73 files reviewed; secrets/endpoint scan clean; largest file uv.lock (48 KB)
  - 73/73 tests passed; lint clean; smoke audit ok (18/18)
  - git identity was unset: a repo-local identity was set with the account email
    (amend with `git commit --amend --reset-author` if a different author is wanted)
  - PLAN.md does not exist in the repo, so there was nothing to check for consistency (open item)
```

## P2 — Dataset preparation and independent evaluation

```text
Phase: P2
Status: PASS (Gate G2)

Objective:
  Pinned dataset acquisition, normalization, deterministic pilot/main-candidate
  sampling, domain evaluators, HumanEval sandbox, MAST observational analysis,
  failure-applicability study, trace-integrity upgrade.

Completed work:
  - Acquisition: 4 datasets pinned by commit/HF revision with sha256
    (configs/datasets/*.yaml); `datasets fetch` refuses checksum mismatches.
    The official HotpotQA host was down, so the HotpotQA-org HF mirror was used;
    its sha256 equals the published LFS oid (D-013).
  - Normalization adapters (GSM8K, HumanEval, HotpotQA) -> Task + hidden Reference;
    byte-identical across reruns.
  - Sampling: seed 42, outcome-independent, 60 pilot / 300 main candidate,
    zero overlap; manifests committed and byte-reproducible.
  - Evaluators:
    - numeric_exact_match (GSM8K)
    - hotpot_answer_em_f1 (official script ported verbatim)
    - humaneval_exec (Docker sandbox)
  - Sandbox: no mounts, no network, non-root, read-only, cap-drop ALL,
    pids / mem / cpu / fsize limits, pinned image; validated (14 tests).
  - MAST: observational summary (1,642 traces) + operator mapping.
  - Applicability: domain x fault matrix grounded in measured task structure.
  - Trace integrity: schema 0.2.0 hash chain + run checksums + audit
    checksums.sha256; v0.1.0 traces still readable.

Files created or modified:
  configs/datasets/*.yaml; data/manifests/{pilot,main_candidate}_manifest.json;
  src/multiagentfailbench/datasets/{sources,base,adapters,prepare}.py;
  src/multiagentfailbench/evaluators/{math,qa,code,sandbox,validation,registry}.py;
  src/multiagentfailbench/observational/mast.py; schemas/{trace,result}.py;
  tracing/{writer,reader}.py; experiments/{runner,audit}.py; cli.py;
  tests: unit/{test_math_eval,test_qa_eval,test_datasets}.py,
         integration/{test_sandbox,test_trace_integrity}.py,
         research/test_dataset_pipeline.py (+ isolation test extended);
  results/tables/{mast_summary,humaneval_reference_validation}.json;
  docs/{dataset_card,dataset_investigation,evaluator_protocol,sandbox_security,
        failure_applicability_matrix,mast_analysis,p3_design}.md;
  docs/{decisions,progress}.md; README.md; CLAUDE.md; Makefile; pyproject.toml (+pyarrow)

Commands executed:
  gh api / HF API (revision and file resolution); curl downloads of the pinned
  files into data/raw (git-ignored); docker pull python:3.11-slim (CPU image);
  multiagentfailbench datasets verify|normalize|sample|build-split|fetch|mast-summary;
  multiagentfailbench evaluators validate-humaneval; pytest; ruff

Tests passed: 152 / 152 (130 pure-offline + 22 Docker / real-data; none skipped)
Tests failed: 0
Lint: ruff check + format clean

Evidence:
  - Counts: GSM8K 1,319/1,319 eligible; HumanEval 164/164; HotpotQA 7,385/7,405
    (20 excluded: input > 12,000 chars).
  - Splits: pilot 60 (20/20/20), main candidate 300 (100/100/100), overlap 0.
  - HumanEval references: canonical 164/164 pass; `pass` stub 0/164 pass.
  - GSM8K references: 1,319/1,319 parse and self-evaluate correct.
  - HotpotQA: 2,000/2,000 references self-evaluate EM = 1 (tested subset).
  - P1 smoke namespace (trace v0.1.0) still audits ok.

Git commit: 86e6153, tag p2-g2-pass (committed 2026-11-28 on instruction; not pushed).
Resource usage: CPU only. Downloads: ~230 MB datasets (mostly MAST, 200 MB)
  + ~46 MB Docker image. No GPU, no model weights, no cloud.
```

### Gate G2

| Criterion | Status | Evidence |
|---|---|---|
| Dataset provenance complete | ✅ | `configs/datasets/*.yaml`, `docs/dataset_card.md`; `test_every_source_has_complete_provenance` |
| Revisions and checksums recorded | ✅ | 40-hex revisions; raw + normalized + split sha256 |
| Pilot / main manifests reproducible | ✅ | byte-identical reruns; `test_normalization_and_manifests_are_reproducible` |
| No pilot/main overlap | ✅ | 0 overlap per dataset; tested |
| Hidden references isolated | ✅ | separate files; AST import test; no reference content in agent contexts (tested on real data) |
| Domain evaluators validated | ✅ | 36 numeric, 8 QA, 14 sandbox tests; reference self-evaluation; HumanEval +/− controls |
| HumanEval sandbox validated or blocked | ✅ VALIDATED | `docs/sandbox_security.md` |
| All offline tests pass | ✅ | 152/152 |
| Lint clean | ✅ | ruff |
| No GPU / paid cloud | ✅ | no NVIDIA GPU on this host; no cloud calls |

### Research risks
1. **Ceiling effects.** GSM8K/HumanEval contamination may push clean TSR near 100% for a 7B model, shrinking injected deltas and recovery headroom.
2. **Re-derivation bypass.** Executors see the full task; in 116/120 HotpotQA tasks the answer appears in the context. Fault effects may be small. The pre-registered lever is the restricted-context variant, decided from pilot data only.
3. **HumanEval semantic validation is weaker** than for GSM8K/HotpotQA (matrix). F2 should be restricted to validated docstring-example corruption.
4. **HumanEval size.** 73% of HumanEval is consumed by pilot + main.
5. **MAST realism gap.** F1 targets a mode that is rare in MAST (2.4: 1.5%). State this as a limitation.
6. **Novelty drift.** Re-run the literature search before P6.

### Remaining blockers
- **P3 needs a vLLM endpoint** (`AFB_QWEN_BASE_URL`) and the GPU host's serving record. Not available from this Mac.
- **`PLAN.md`** (master plan) is not in the repo.
- **Paper title** still provisional.

### Next action
- ~~Commit P2~~: done, `86e6153` with tag `p2-g2-pass` (not pushed).
- Provide GPU endpoint details. Then P3 per `docs/p3_design.md`: research prompts, B0–B3 including the matched-budget B1, the E0 pilot (720 runs) after a 24-run smoke.

## P3 (partial) — endpoint-independent blocks P3-B02..B05

Authorized 2026-11-28 ("yes to both": commit P2, then start P3-B02..B05 before the endpoint is available). Offline only. No model inference, GPU or cloud.

| Block | Status | What | Evidence |
|---|---|---|---|
| P3-B02 | PASS | per-condition verifier reject policy; `verifier_decision`, `candidate_answer` and `candidate_evaluation` on every run; sandbox concurrency cap; `SandboxUnavailable` → unscored and re-evaluable (`experiment reevaluate`) | D-021, D-023; tests in `test_p3_baselines.py` |
| P3-B03 | PASS | `self_consistency` workflow (B1) with a reference-free answer-key vote; sample 0 seed-matched to B0 | D-020; 7 tests |
| P3-B04 | PASS | `experiment replay` identity replay sets with matched downstream seeds; audit covers the sets | D-025; 3 tests, including a tamper test |
| P3-B05 | PASS | `experiment metrics` → `metrics.json` and `evaluation_results.parquet` (TSR with task-clustered bootstrap CI, verifier false accept/reject, usage per source, latency, variability, clean-qualified subset, replay agreement) | D-022; 4 tests |

- **Tests:** 178 passed, 0 skipped (152 from before plus 26 new). Lint clean.
- **`make smoke-p3`:** 30 mock runs plus 6 replays, metrics written, audit ok.
- **P1 smoke namespace** `4a8be566086c`: audit ok, 18 runs on trace schema 0.1.0, hash unchanged (D-024).
- **Correction:** earlier today I reported "P1 smoke audit ok" from `audit --backend mock`. That command audits namespace `3902c6f1a4d5`, which does not exist on disk. The real P1 namespace is the one created without the flag (`4a8be566086c`), and it does audit ok.
- **Environment note:** Docker Desktop on this Mac sometimes doesn't respond to the first `docker image inspect` after sitting idle, and the 14 Docker tests then skip. Rerunning fixes it. The new unscored path (D-021) is what protects real E0 scoring from this.

### Still blocked on the endpoint
3.1 research prompts, 3.2 output-format policy, 3.5 the `e0_pilot.yaml` config (it depends on the v1 prompt hashes), and 3.8 the smoke run on the real endpoint followed by E0.

## P3 (partial): offline preparation O11–O16

Authorized 2026-11-28 ("P3 Offline Completion and GPU Readiness Authorization"). Offline only. No real-model inference, GPU, cloud resources or main-candidate tasks. **Gate G3: PENDING.** Full report: `docs/p3_offline_readiness.md`. Per-block timing: `docs/block_tracking.jsonl`.

| Block | ETA | Actual (UTC) | Status | Evidence |
|---|---:|---|---|---|
| O11 commit P3-B02..B05 | 5–10 min | 20:50:41–20:51:01 (20 s) | PASS | `9298c9b`; no tag; not pushed; secrets/URL scan clean |
| O12 prompt drafts | 15–25 min | 20:51:06–21:01:21 (overlaps O13/O14) | PASS | `v1-draft.1` unqualified (D-026); 33 contract tests |
| O13 output-format policy | 10–20 min | same interval as O12 | PASS | `strict_json` / `server_json_schema`; `experiment output-format`; D-028 |
| O14 E0 draft + dry run | 10–20 min | 20:55:52–20:59:46 | PASS | `e0_pilot.draft.yaml` 720 runs; draft guard (D-029); pilot split 18/42/6 (D-030); dev and smoke draft configs |
| O15 GPU runbook | 10–15 min | 20:59:46–21:01:21 | PASS | `docs/gpu_qualification_runbook.md` |
| O16 validation + report | 10–15 min | 21:01:21–~21:04 | PASS | 226/226 tests (0 skipped, 14 Docker); lint clean; full mock E0 + replay + audit ok |

Total actual: about 13 min against an estimated 60–105 min. O12–O14 were interleaved, so their intervals overlap and are not additive. Remaining offline ETA: 0. GPU blocks G01–G06 have a preliminary estimate of 95–220 min. G07 is TBD until G05 is measured, and G08 is estimated at 20–40 min.

- **E0 run count: 720.** B1 = self-consistency only. A self-refine fifth baseline would make 900 and is excluded (D-027).
- **Tests:** 226 passed, 0 failed, 0 skipped (178 earlier, 33 new prompt-contract tests and 15 new readiness tests). The existing namespaces `4a8be566086c` and `70c6016d6e1f` keep their hashes and audit ok.
- **Git:** `9298c9b` (O11). The O12–O16 commit follows this entry. No tags, no push.

### Still blocked on the endpoint
G01–G08 (runbook). Needed from the user: `AFB_QWEN_BASE_URL` (env only), the serving record from runbook §2, confirmation of background traffic, and authorization for G01–G06.

## P3 (partial): GPU qualification G00–G06

Authorized 2026-12-01 ("AgentFailBench — GPU Qualification and G01–G06 Authorization"). gpu-node-1 only, over the wired network. Read-only on the host, with no restarts, config changes, cache resets, sudo, downloads or installs. gpu-node-2 untouched. **Gate G3: PENDING. G07 not started. No tag, no push.** Full report: `docs/p3_gpu_qualification.md`. Timing: `docs/block_tracking.jsonl`.

| Block | ETA | Actual (UTC) | Status | Evidence |
|---|---:|---|---|---|
| G00 connectivity | 2–5 min | 02:58:24–02:58:26 (2 s) | PASS | ping, SSH key auth, `/v1/models` = Qwen2.5-7B-Instruct |
| G01 serving metadata | 5–15 min | 02:58:34–03:00:28 (1m54s) | PASS | vLLM 0.17.1, revision `a09a3545…`, float16, 4096, gpu_mem **0.80** (docs: 0.85), prefix caching on; the server applies generation_config sampling defaults |
| G02 minimal inference | 5–15 min | 03:00:53–03:03:01 (2m08s) | PASS | P1–P7 pass; usage server_reported; overflow → 400; `max_tokens` 768 so all pilot tasks fit (D-031) |
| G03 prompt dev | 20–60 min | 03:03:01–03:07:54 (4m53s) | PASS | v1-draft.1 26.3% invalid → v1-draft.2 5.6% (strict); 1 of 3 revisions |
| G04 output format | 10–25 min | 03:07:54–03:09:47 (1m53s) | PASS | server_json_schema 0.0% invalid → selected (D-032) |
| G05 smoke | 10–40 min | 03:09:47–03:10:58 (1m11s) | PASS | `p3_smoke_real/8fc1c1bb0262`: 24/24 completed, 54 calls, 0 invalid / unscored, audit ok |
| G06 audit + estimate | 5–15 min | 03:10:58–03:14:14 (3m16s) | PASS | report; 228/228 tests; lint clean |

- **E0 estimate (ESTIMATE):** baseline 720 runs / 1,620 calls, ≈1.23 M input + 0.20 M output tokens, ≈11–14 min at concurrency 8 (≈74 min sequential). Identity replays 180 runs / 360 calls, ≈2.5–3 min. G07 recalibrated: 35–60 min. G08: 20–40 min.
- **Background traffic:** none during measured blocks (server request deltas equal our call counts). Dedicated access is **not confirmed**.
- **Changes:** D-031 (explicit `top_k` / `repetition_penalty`; hash-neutral when unset; pinned model config `qwen2.5-7b-vllm-node1.yaml`; `max_tokens` 768), D-032 (v1-draft.2 + server_json_schema), D-033 (LLM-as-a-Verifier noted for pre-P6, not read). New non-draft configs: `p3_prompt_dev_v1d1|v1d2|v1d2_sjs.yaml`, `p3_smoke_real.yaml`. Drafts untouched. Existing namespaces keep their hashes.
- **Git:** uncommitted working-tree changes. Not committed, tagged or pushed.

### Needed for G07
Explicit G07 authorization; confirmation that gpu-node-1 is dedicated for about 1 h; approval to copy v1-draft.2 → `v1` (qualified) and create `e0_pilot.yaml` (non-draft).

## P3 COMPLETE: E0 clean baseline (G07–G08), Gate G3 PASS

Authorized 2026-12-01 ("G07–G08 Authorization — E0 Clean Baseline Experiment"). gpu-node-1 only, reserved by the user for the window (confirmed 13:17 UTC). gpu-node-2 was not used and no server changes were made. **Gate G3: PASS.**
- Report: `docs/p3_g3_report.md`. Results: `docs/p3_e0_results.md`. Tables: `results/tables/e0/`.
- Local tag `p3-g3-pass`, **not pushed**.
- The project was renamed to MultiAgentFailBench during G07-B02, at the user's request (D-034).

| Block | ETA | Actual (UTC) | Status | Evidence |
|---|---:|---|---|---|
| G07-B01 review + commit G00–G06 | 2–5 min | 12:23:39–12:24:05 (26 s) | PASS | `732bbfe`; no secrets, IPs or traces; 7 namespace hashes unchanged |
| (inserted) rename | — | 12:26:56–12:27:58 (62 s) | PASS | `e494501`; hashes unchanged; audits ok (D-034) |
| G07-B02 promote v1, freeze E0 | 3–5 min | 12:24:18–12:29:02 (3m42s excl. rename) | PASS | v1 ≡ v1-draft.2 (byte and hash); `e0_pilot.yaml` hash `99487b39ef44` (D-035) |
| G07-B03 preflight | 3–5 min | 12:29:12–12:33:30 (4m18s) + 44 min wait for the reservation | PASS | health, identity, idle GPU, counter unchanged since 03:10; sandbox 164/164; dry run 720 / 1,620 |
| G07-B04 720 baseline runs | 11–14 min | 13:17:47–13:28:49 (11m02s) | PASS | 720/720, 1,620 calls, Δcounter = 1,620 |
| G07-B05 180 identity replays | 3–5 min | 13:29:03–13:31:06 (2m03s) | PASS | 180/180, 360 calls, Δcounter = 360 |
| G07-B06 audit | 3–5 min | 13:31:38–≈13:34 (≈2m20s) | PASS | audit ok; leakage 0 hits; resume no-op; 0 unmatched requests |
| G08-B01 analysis | 5–10 min | 13:32:15–13:35:38 (3m23s) | PASS | metrics + `scripts/e0_analysis.py` |
| G08-B02 G3 report + commit + tag | 3–5 min | 13:35:38–13:37:35 | PASS | this section, `p3_g3_report.md` |

Active time was about 33 min against an ETA of 33–54 min, excluding the 44 min reservation wait.

- **E0 (held-out, 42 tasks):**
  - TSR: B0 .833, B1 .849, B2 .794, B3 .690. Invalid output 0.0%; evaluation coverage 100%.
  - Verification lowers TSR by −.103 [−.175, −.032]. The verifier never rejects. `revise` broke 17 correct candidates and fixed 4. False acceptance 13.8%.
  - These are diagnostic results, not main-study evidence (D-036).
- **Noise floor:** seed-matched identity replay success agreement .989; identical answers .978.
- **Resources:**
  - Baseline: 1.24 M input / 0.19 M output tokens, 11 m 02 s.
  - Replays: 0.32 M / 0.03 M, 2 m 03 s.
- **Open item:** the Docker test probe has given a false negative since G07 (D-037). Scoring is unaffected.

### Next
P4 (failure injection) needs its own authorization. Proposed blocks are in `docs/p3_g3_report.md` and in the summary to the user. Nothing from P4 has been started.

## P4 COMPLETE: fault operators F1/F2 and development-only injection pilot, Gate G4 PASS

Authorized 2026-12-01 ("MultiAgent-Fail — G3 Acceptance and P4 Authorization").
- Real-model work ran on gpu-node-1 only, after the user confirmed the reservation. gpu-node-2 was not used. No server, serving or sampling changes.
- Report: `docs/p4_g4_report.md`. Results: `docs/p4_pilot_results.md`. Protocol: `docs/p4_fault_protocol.md`. Tables: `results/tables/p4/` and `results/tables/p4_mock/`.
- Local tag `p4-g4-pass`, **not pushed**. (The P3 commits and `p3-g3-pass` were pushed on 2026-12-01 at the user's request.)

| Block | ETA | Actual (UTC) | Status | Evidence |
|---|---:|---|---|---|
| P4-B01 Docker discovery + regression | 5–10 min | 22:52:27–23:08:20 (15m53s wall, incl. ~10 min of idle-timer waits for the repro and the regression) | PASS | Resource Saver root cause, reproduced; probe fixed; 261 passed, 0 skipped; docker 14/14 (D-037a) |
| P4-B02 taxonomy + protocol | 15–30 min | ≈22:54:30–22:59:00 (≈4.5 min, during a B01 wait) | PASS | `p4_fault_protocol.md` frozen; taxonomy and matrix updated (D-038) |
| P4-B03 operators + validation | 20–40 min | ≈22:59:00–23:08:40 (≈9.7 min, overlapping B01) | PASS | `injection/`, `fault_validation.py`, `experiments/injection.py`, CLI, ~30 tests |
| P4-B04 mock smoke + audit | 5–10 min | 23:08:51–23:10:03 (1m12s) | PASS | 145/145 branches; audit ok; E1–E5 290 checks; resume no-op |
| P4-B05 dev real-model pilot | 15–30 min | 23:10:13–23:11:00 and 00:01:47–00:03:37 (≈2.8 min active; ~51 min waiting for the reservation answer) | PASS | 145/145, 216 calls, Δcounter 216, audit ok |
| P4-B06 analysis + G4 report | 10–20 min | 00:03:37–00:05:32 | PASS | this section, G4 report, D-040 |

- **Injection quality:**
  - Applicable F1 33/72 and F2 40/72; 36 branches excluded by protocol (HumanEval).
  - 125 invalid candidates rejected before execution.
  - Executed injections 73/73 structurally and semantically valid, with manual review 73/73.
- **Controls:** identity reproduces E0 success 36/36. The placebo changed 5/18 L1 answer texts.
- **Behaviour (dev, diagnostic):**
  - F2 paired: identity better 12, injected better 2, equal 26.
  - F1: 2 / 1 / 30, not reliably measurable under full task context.
  - F2 L2 S2 (corrupted answer): verifier revised or rejected 9/11; clean-qualified recovery 3/6.
- **Resources:** 210,706 input / 16,367 output tokens (server_reported); 58 s of GPU wall clock.

### Next
P5 needs its own authorization. Proposed blocks are in the P4 completion summary to the user. Nothing from P5 has been started.

## P5 COMPLETE: protocol v2, context 2×2, dev pilot v2, main-study candidate — Gate G5 PASS

Authorized 2026-12-02 ("MultiAgent-Fail — G4 Acceptance and P5 Authorization"), with a mid-phase status-check instruction after B03 was interrupted.
- Real-model work ran on gpu-node-1 only, after the user confirmed the reservation. gpu-node-2 was not used. No serving, sampling or prompt changes.
- Report: `docs/p5_g5_report.md`. Results: `docs/p5_pilot_results.md`, `docs/p5_context_analysis.md`, `docs/p5_main_study_sizing.md`. Design: `docs/p5_fault_protocol_v2.md`, `docs/p5_verifier_extension_design.md`. Tables: `results/tables/p5/`, `results/tables/p5_mock/`.
- Local tag `p5-g5-pass`, **not pushed**.

| Block | ETA | Actual (UTC) | Status |
|---|---:|---|---|
| P5-B01 protocol v2 | 10–20 min | 00:49:00–00:50:01 (1 m 01 s) | PASS |
| P5-B02 implementation + mock | 10–25 min | 00:52:04–00:59:20 (7 m 16 s) | PASS |
| P5-B03 dev pilot v2 | 5–15 min | 00:59:25–01:19:00; active ≈ 6.6 min (dry run/preflight 55 s; interrupted session; R01–R04: 16 s, 18 s, 3 m 44 s, 5 s). Excluded: the reservation wait and the post-interrupt pause | PASS |
| P5-B04 analysis + sizing | 10–20 min | 01:19:13–01:22:59 (3 m 46 s) | PASS |
| P5-B05 candidate manifest | 10–20 min | 01:22:59–01:23:54 (55 s; config drafting overlapped B03-R03) | PASS |
| P5-B06 literature + G5 | 10–20 min | 01:23:54–01:25:18 (paper inspection and literature drafts overlapped B03-R03) | PASS |

**Overlapping intervals:**
- The paper fetch (subagent, 00:50–00:52) overlapped B01/B02.
- B06 paper inspection, the literature, novelty and E5 drafts, and the B04/B05 scripts and configs overlapped B03-R03 (01:15–01:19). This was CPU work only.

**Key results (dev, diagnostic; D-043):**
- **Placebo:** correctness change .099. It is the noise floor.
- **F2 at L2:** S2 net +.30 [.07, .57].
- **F1:** Δ_full ≈ 0 because of re-derivation. Restricted interaction +.32 [.09, .55].
- **Taxonomy coverage:** .947.
- **Resources:** 958 calls; 952,958 / 70,018 tokens; 3 m 44 s of GPU wall clock for 603 branches.
- **Main-study candidate:** 200 tasks × 3 reps, ≈ 17.8 K calls (D-044, requires P6 review).
- **D-033 updated after reading the paper** (D-042).

### Next
P6 needs its own authorization. Nothing from P6 has been started. No main experiment has been run, and the protocol is not frozen.

## P6 COMPLETE: protocol preparation and research freeze `main-study-v1` — Gate G6 PASS

Authorized 2026-12-02 ("MultiAgent-Fail — P5 Review and P6 Research Freeze Authorization").

**Scope:** protocol preparation and freeze only.
- No model inference, GPU use or serving changes.
- No main-candidate source runs or fault experiments; those move to P7.

**Outputs:**
- Report: `docs/p6_g6_report.md`. Preregistration (local, v1.0, not externally deposited): `docs/p6_preregistration.md`.
- Literature and novelty: `docs/p6_literature_update.md`, `docs/p6_novelty_review.md`. Power: `docs/p6_power_analysis.md`.
- Frozen package: `data/manifests/main_study_v1.json` + `.sha256` (37 files). Tables: `results/tables/p6/`.
- Local tag `p6-g6-pass`, **not pushed**.

| Block | ETA | Actual (UTC) | Status |
|---|---:|---|---|
| P6-B01 G5 verification | 3–5 min | 01:34:43–01:37:06 (2 m 23 s) | PASS |
| P6-B02 literature and novelty | 20–40 min | 01:37:06–01:42:26 (5 m 20 s; 6 parallel retrieval agents) | PASS |
| P6-B03 hypotheses, estimands, statistics | 15–25 min | 01:42:26–01:46:40 (4 m 14 s; preregistration text written inside B05) | PASS |
| P6-B04 power and resources | 10–20 min | 01:46:40–01:47:40 (1 m; power doc written inside B05) | PASS |
| P6-B05 freeze package | 10–20 min | 01:47:40–01:52:09 (4 m 29 s) | PASS |
| P6-B06 audit, G6, commit | 5–10 min | 01:52:09 to the commit (see `block_tracking.jsonl`) | PASS |

Total active time was about 21 min, against a preliminary ETA of 63–120 min. Literature reading was parallelised, and the documents are tagged by reading depth.

**Key results:**
- **Primaries** (Holm over 2):
  - H1: F2 at L2 (executor→verifier).
  - H2: F2 at L1, full context (planner→executor).
  - Estimand: task mean of (placebo-arm − fault success). Clean-vs-fault and clean-vs-placebo are reported separately (D-047).
  - **Open interpretation:** the authorization wording "executor-to-verifier" for both primaries. A v1.1 is needed before execution if two L2 hypotheses were intended.
- **Key secondary:** the F1 context interaction, with restriction-induced and injection-induced degradation reported separately.
- **MDE** (80%, Holm worst case): ≈ .07–.12. Δ = .05 is not reliably detectable (D-048).
- **Budget:** 600 source runs + ≈ 10,083 branches = ≈ 17,767 calls (ceiling 21,000); 17.7 M / 1.3 M tokens; 75–121 GPU minutes.
- **Execution gate** (D-049): frozen configs are non-draft but refused for real backends until a hash-bound approval record exists. None exists.
- **Regression:** 309 tests passed, 0 skipped; Docker 14/14; lint clean; freeze validation 35/35.
- **Historical results:** byte-identical (3,759 raw files).
- **Environment:** `make test` needs `uv run python -m pytest` until the venv is rebuilt (D-045).

### Next
P7 (main-study execution) needs its own authorization and a gpu-node-1 reservation. Nothing from P7 has been started.

## P7 COMPLETE: confirmatory main study `main-study-v1` — Gate G7 PASS

Authorized 2026-12-02 ("Autonomous Overnight Execution: P7, P8, and P9").
- Real-model work ran on gpu-node-1 only, after preflight. gpu-node-2 was not used. No serving changes.
- Report: `docs/p7_g7_report.md`. Results: `docs/p7_results.md`. Tables: `results/tables/p7/` (checksummed).
- Local tag `p7-g7-pass`, **not pushed**.

| Block | ETA | Actual (UTC) | Status | Calls |
|---|---:|---|---|---:|
| P7-B01 preflight + approval | 5–10 min | 02:20:49–02:21:55 (1 m 06 s) | PASS | 0 |
| P7-B02 regression + mock | 5–10 min | 02:21:55–02:23:10 (1 m 15 s) | PASS | 0 |
| P7-B03 600 source runs | 12–15 min | 02:23:18–02:36:40 (13 m 22 s) | PASS | 1,800 |
| P7-B04 audit + planning | 3–5 min | 02:36:58–02:38:30 (1 m 32 s) | PASS | 0 |
| P7-B05 10,019 branches | 62–109 min | 02:38:45–03:39:47 (61 m 02 s) | PASS | 15,877 |
| P7-B06 integrity audit | 5–10 min | 03:39:59–03:41:06 (1 m 07 s) | PASS | 0 |
| P7-B07 analysis + G7 | 10–20 min | 03:41:06–03:42:38 (1 m 32 s; result docs drafted during B05/B06) | PASS | 0 |

**Results** (confirmatory; frozen plan):
- **H1** .157 [.112, .202], Holm p = 2e-5: supported.
- **H2** .070 [.031, .109], Holm p = 6.6e-4: supported.
- **S1** F1 × context interaction .266 [.193, .341]. Clean restriction cost .000. F1 under full context −.023 (null).
- **Verifier-induced degradation on clean candidates:** .227.

**Resources:** 17,677 calls (16.93 M input / 1.31 M output tokens); about 74 GPU minutes.

**Completion:** P7 100%; P8 0% (plan and harness ready, mock-smoked); P9 about 15% (design documents drafted).

## P8 COMPLETE: exploratory research — Gate G8 PASS

- **Plan:** `docs/p8_plan.md`, fixed before execution.
- **Reports:**
  - `docs/p8_verifier_reliability_report.md`
  - `docs/p8_topology_report.md`
  - `docs/p8_recovery_report.md`
  - `docs/p8_risk_prediction_report.md`
  - `docs/p8_placebo_robustness_report.md`
  - `docs/p8_integrated_analysis.md`
  - `docs/p8_g8_report.md`
- **Tables:** `results/tables/p8/`, checksummed.
- **GPU collection:** 03:43:13–04:38:27 (55 min). 10,390 calls, all sessions traffic-clean. Analysis and reports: 04:38:42–04:43:36.

**Key (exploratory) results:**
- Rewriting verifier vs none: .540 vs .655 (eval).
- Single .725 and SC3 .750 beat the B3 chain (.540).
- Risk-aware recovery: +.06 [.02, .10] at B2.
- Damage is unpredictable (AUROC ≈ .5).
- Placebo churn is about 13%, with no bias.

**Completion:** P7 100%; P8 100%; P9 about 35%.

## P9 COMPLETE: consolidation — Gate G9 PASS (live cross-model validation BLOCKED, documented)

- **Final report:** `docs/p9_final_report.md`. Criteria: `docs/p9_plan.md`.
- **Documents:** `docs/p9_novelty_matrix.md`, `docs/p9_statistical_review.md`, `docs/p9_reproducibility.md`, `docs/p9_cross_model_design.md`, `docs/paper_contributions.md`, `docs/rl_followup_design.md`, `PLAN.md`.
- **Paper:** `paper/multiagentfail_draft.md`; figures and tables in `paper/figures/`; claim check `results/tables/p9/paper_claim_check.json` (42/42).
- **Resources:** 0 model calls.

**Overnight totals:**
- 28,067 calls (P7 17,677 + P8 10,390; ceiling 36,000).
- 27.59 M input / 2.15 M output tokens.
- About 130 GPU minutes on gpu-node-1.
- Window 02:20:49 to about 04:52 UTC.

**Completion:** P7 100%; P8 100%; P9 100% (with the cross-model limitation).

### Next
Cross-model validation, prompt-strengthening decisions and the recovery follow-up each need a separate authorization (`docs/p9_final_report.md` §10). Nothing is pushed.

## P10 COMPLETE: cross-model replication, heterogeneous verification, prompt robustness, recovery pilot — Gate G10 PASS

All times are **New York (ET)**, 2026-12-02. Machine logs (`block_tracking.jsonl`) keep UTC.
- **Report:** `docs/p10_g10_report.md`. Protocol: `docs/p10_protocol.md`. Local tag `p10-g10-pass`, **not pushed**.
- **GPU:** gpu-node-1 (Qwen) and gpu-node-2 (Mistral; server started with user approval), 7:30–10:11 AM.
- **CPU-only completion:** 5:23–about 5:35 PM, under the user's window extension. There was an idle gap from 10:11 AM to 5:23 PM after a session restart.

| Block | ETA | Actual (ET) | Status | Calls |
|---|---:|---|---|---:|
| B01 preflight + freeze | 10–20 min | 7:30–7:40 AM | PASS | 61 |
| B02 Mistral replication | 75–150 min | 7:59–10:03 AM (GPU); 5:23:43–5:24:28 PM (finalize) | PASS | 16,569 |
| B03 heterogeneous verification | 30–60 min | 7:39–8:10 AM | PASS | 2,400 |
| B04 strengthened prompts 2×2 | 40–80 min | 7:40–8:26 AM (GPU); 5:24–5:26 PM | PASS | 3,400 |
| B05 signal feasibility | 20–40 min | 8:07–8:10 AM | PASS | 0 |
| B06 selective-recovery pilot | 30–60 min | 8:25–8:33 AM and 10:03–10:11 AM (GPU); 5:24–5:26 PM | PASS | 4,800 |
| B07 RL feasibility | 20–40 min | 5:26:10–5:27:20 PM | PASS | 0 |
| P11 design (design only) | — | 5:27:20–5:28:09 PM | PASS | 0 |
| B08 analysis, paper, G10 | 30–60 min | 5:28:45 PM to the commit | PASS | 0 |

**Total:** 27,230 calls (ceiling 36,000). All sessions traffic-clean.

**Key results:**
- **Replication:** H1, H2 and S1 replicate on Mistral.
- **Verification:** harm is prompt-specific; heterogeneous verification helps only strong-checks-weak.
- **Recovery:** +.060 [.020, .100] over no verifier at +2 calls, driven by a same-model resample.
- **RL:** not recommended (single-step selection).

**Completion:** P10 100%.

### Next
P11 (Adaptive Multi-Tier Verification) is designed but not authorized. It needs its own authorization.

## P11: Adaptive Multi-Tier Verification and System-Level Failure Injection (complete; G11 PASS)

**Authorization:** user P11 authorization on 2026-12-02.
**Window:** 6:12 PM to 4:12 AM ET.
**Limits:** 40,000 calls in total, 4,000 for the pilot, $0, no downloads, no infrastructure changes.
**Protocol:** `docs/p11_protocol.md` (frozen; D-062).
**State:** `results/tables/p11/state.json`. Times are ET; machine logs stay in UTC.

| Block | ETA | Actual (ET) | Status | Calls |
|---|---:|---|---|---:|
| B01 protocol, split, literature | 10–20 min | 6:12–6:22 PM | PASS | 0 |
| B02 reference architecture | 20–40 min | 6:22–6:25 PM | PASS | 0 |
| Candidate pools (both nodes) | 40–60 min | 6:21–7:04 PM | done | 8,497 |
| B5 strengthened verifier | 10 min | 6:56–7:10 PM | done | 998 |
| B03 light verification | 20–40 min | 6:36–7:35 PM (waited on pools) | PASS | 0 |
| B04 strong-verifier qualification and freeze | 30–60 min | 7:00–7:35 PM (Qwen frozen 7:22, Mistral 7:29) | PASS | 6,912 |
| B05 controller (implemented in B02, frozen in B04) | — | — | PASS | 0 |
| B06 pilot qualification | 30–60 min | 7:05–7:35 PM | PASS | 516 pilot |
| Heterogeneous SV (Qwen judges Mistral) | 5 min | 7:22–7:25 PM | done | 714 |
| B07 failure injection (with injected and L3 SV) | 60–90 min | 7:05–8:19 PM | PASS | 12,974 |
| B08 matched-budget comparison | 30–60 min | 7:40–8:22 PM | PASS | 0 |
| B09 budget analysis, controller feasibility | 20–40 min | 7:40–8:22 PM | PASS | 0 |
| B10 figures, paper, audits, G11, final report | 60–120 min | 7:40–8:30 PM | PASS | 0 |

**Total:** 30,174 of 40,000 calls; 516 of 4,000 pilot calls. Traffic is clean on both nodes; the one −1 residual is explained (D-065).

**Results:**
- **H11-1:** AMTV-sep minus ASC = −.017 [−.047, .010]. **Not supported**; ASC was also cheaper.
- **H11-2:** damage under B4 minus damage under AMTV = +.114 [.062, .171]. **Supported.**
- **H11-3:** placebo-controlled DID = +.080 [.031, .130]. **Supported**, with the same direction on Mistral.
- **Exploratory:** the strong-verifier tier added no detectable accuracy over a third sample on either model.

Reports: `docs/p11_g11_report.md` and `docs/p11_final_report.md`.

**Completion:** P11 100%. Stopped after G11 and the final report. Not pushed.

**Deviations so far:**
- D-065: traffic residual −1, caused by a request the server rejected.
- D-066: the freeze runs per model and is write-once.
- D-067: Mistral injection uses a structural applicability subset.
- D-068: the live pilot ran clean on its third attempt; 14 calls were wasted.

## P12: Stronger verifier scaling validation (complete; G12 — see `docs/p12_g12_report.md`)

**Authorization:**
- P12 brief received 9:29 PM ET on 2026-12-02.
- Full owner authorization (D-072) at about 9:46 PM: root credentials of the personal account, no monetary or call ceiling, all five models, and 572 local GPU calls.

**Protocol:** `docs/p12_protocol.md`, frozen v1 before the first Bedrock call (D-073).
**State:** `results/tables/p12/state.json`. Times are ET; machine logs stay in UTC.

| Block | ETA | Actual (ET) | Status | Bedrock calls | Input / output tokens | $ |
|---|---|---|---|---:|---:|---:|
| B01 preflight | 10–15 min (revised: + owner decision) | 9:29–9:48 PM | PASS | 20 | 11.5K / 5.3K | 0.01 |
| B02 adapter | 15–25 min | 9:37–9:52 PM | PASS (offline tests; live at smoke) | 0 | — | — |
| B03 dev qualification + local Mistral-7B matched pairs | 20–40 min | 9:48–9:54 PM | PASS | 1,240 (+572 local) | 1.66M / 0.22M | 0.97 |
| B04 eval verification + strong-model generation | 30–60 min | 9:50–10:14 PM | PASS | 3,510 | 3.44M / 0.70M | 2.59 |
| B05 failure injection | 30–60 min | 9:58–10:15 PM | PASS | 4,768 | 5.00M / 0.72M | 2.99 |
| B06 analysis and figures | 10–20 min | 9:58–10:20 PM | PASS | 0 | — | — |
| B07 paper and G12 | 15–30 min | 10:20–10:26 PM | PASS | 0 | — | — |

**Total:** 9,538 Bedrock calls, $6.56; 572 local GPU calls (traffic clean). The runaway guard was never approached.

**Results:** `docs/p12_final_report.md`.
- **Selection:** larger verifiers select better, .79–.85 vs .60–.63 on one-correct pairs. Not Holm-significant (n = 48).
- **H12-2:** AMTV(gpt-oss-120b) − ASC = +.013 [−.017, .043]. **The P11 negative finding persists.**
- **Generation:** strong-model direct answering (.797) and its ASC (.810) are at least as accurate as any AMTV configuration.
- **Faults:** placebo-controlled fault damage within AMTV is .049 with the local 7B verifier vs .011–.021 with Bedrock verifiers. H12-5 is not Holm-significant.

**Deviations:** D-072, D-073, D-075, D-076, D-077, D-078, D-079 (frozen runner restored).
