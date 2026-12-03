# Decision Log

Format: ID · Date · Context · Alternatives · Rationale · Evidence · Impact on validity.
Status: **PROPOSED** means it awaits PI confirmation; **ACCEPTED** means it has been confirmed.

---

### D-001 · 2026-11-27 · Reframe the primary contribution to resource-constrained recovery (Direction C) — ACCEPTED (PI, 2026-11-27; title still open)
- **Context:** P0 found heavy prior coverage of controlled MAS fault injection (MAS-FIRE, Huang et al., AES) and of paired propagation measurement (ErrPropBench-10, CAR, AgenTracer, ReplayRCA).
- **Alternatives:** A (cross-domain injection) or B (counterfactual propagation) as the headline.
- **Rationale:** C has the least verified overlap. Self-Healing is single-agent, attempt-matched only and uses proxy cost. ErrPropBench uses a one-node repair with no matched-compute baseline.
- **Evidence:** `docs/literature_review.md` §1.4, §2.3; `docs/novelty_matrix.md`.
- **Impact:** E5/E6 become the primary experiments. E1–E3 are sized to support them. The paper title should change.

### D-002 · 2026-11-27 · Treat counterfactual replay as method, not contribution — PROPOSED
- **Rationale:** at least five 2026 works already use executed counterfactual replay.
- **Impact:** Related Work must cite them. The claimed novelty drops to the noise-floor calibration.

### D-003 · 2026-11-27 · A clean-vs-clean noise floor is mandatory, and replay must record full sampling state — PROPOSED
- **Context:** Pakhomov & Nijkamp (arXiv:2611.05650) report that restored snapshots diverge from live runs unless RNG position is restored.
- **Decision:**
  - Record the per-request `seed` sent to vLLM, batch-invariance settings and the vLLM version.
  - Treat paired branches as *statistically* paired, not deterministic.
  - Estimate the divergence rate of clean replays empirically.
- **Impact:** without this, injected-vs-clean deltas could not be separated from sampling noise.

### D-004 · 2026-11-27 · Core injection operators are rule-based, not LLM-generated — PROPOSED
- **Alternatives:** an LLM injector, as used by ErrPropBench and by MAS-FIRE for semantic faults.
- **Rationale:** determinism, exact before/after records, and semantic validation against hidden references. This also distinguishes our work from the LLM-injector approach in prior work.
- **Impact:** narrower fault realism (state it in Limitations) in exchange for validity.

### D-005 · 2026-11-27 · A matched-compute single-agent baseline (B1) is a primary comparator, including for recovery — PROPOSED
- **Rationale:** the literature shows self-consistency and resampling at equal compute often match multi-agent methods. ErrPropBench's single-agent baselines are explicitly not token-matched.
- **Impact:** a recovery policy counts as "effective" only if it beats equal-budget resampling.

### D-006 · 2026-11-27 · HumanEval execution only inside a validated Docker sandbox — ACCEPTED (master plan §7.4)
- Docker Desktop 29.3.0 is present on the host. HumanEval stays blocked until sandbox tests pass in P2.

### D-007 · 2026-11-27 · Do not redistribute HotpotQA-derived text — PROPOSED
- **Rationale:** the data is CC BY-SA 4.0 (share-alike).
- **Decision:** release IDs, manifests and checksums only, plus scripts to regenerate the data.

### D-008 · 2026-11-27 · Workflow termination "completed" is separate from task success — ACCEPTED (P1)
- **Context:** the plan lists "Success" as a termination reason, but only the independent evaluator can decide task success.
- **Decision:** the workflow reports `completed` (a final answer was produced). Success is recorded only in `EvaluationResult`. A verifier `reject` ends with `rejected` and `final_answer=None` in the P1 skeleton. P3 may make reject handling a configurable policy.
- **Impact:** stops a workflow-level "success" from being read as task correctness.

### D-009 · 2026-11-27 · Strict output parsing in P1 — ACCEPTED (P1), revisit in P3
- Agent outputs must be one JSON object with exactly the schema keys. Unknown keys cause `invalid_output`.
- Only code fences and surrounding prose are tolerated.
- P3 must measure the invalid-output rate on real models before deciding whether to relax this. Any relaxation is versioned and applies to every condition.

### D-010 · 2026-11-27 · Seed derivation — ACCEPTED (P1)
- Run seed = f(sampling.seed, experiment seed, task_id, repetition). It is independent of the condition, so all conditions in one (task, rep) cell share a seed.
- Per-call seed = f(run seed, role, chain position).
- A replay branch that reuses the source run seed therefore sends the same seed to each downstream agent.
- Matched seeds do **not** guarantee deterministic vLLM output (see D-003). The noise floor must still be measured.

### D-011 · 2026-11-27 · Trace integrity scope — ACCEPTED (P1)
- Message content is hash-protected and re-verified on every trace read.
- Other event payloads (e.g., raw model text) are not individually hashed. Per-namespace `checksums.sha256` (plan §19) will cover whole files from P3 onward.

### D-012 · 2026-11-28 · HotpotQA supplied-context protocol frozen (adapter v1.0.0) — ACCEPTED (P2)
- All supplied paragraphs in original order, rendered `[k] title\nsentences`. No supporting-fact markers. No truncation. No retrieval.
- Records whose rendered input exceeds 12,000 characters are excluded before sampling (20 of 7,405).
- The cap was set in code before the length distribution was inspected, and is based on the 8k-token context budget.
- **Impact:** reported as supplied-context QA. Any change means a new adapter version, new checksums and new manifests.

### D-013 · 2026-11-28 · HotpotQA from the HF mirror — ACCEPTED (P2)
- **Context:** the official host was unreachable (HTTP 000).
- **Alternatives:** wait for the host; use an unofficial copy.
- **Decision:** use `hotpotqa/hotpot_qa`, maintained by the HotpotQA organization, pinned by commit. The file sha256 equals the published LFS oid.
- **Impact:** provenance is documented. If the official host returns, the official file's checksum can be compared against this one.

### D-014 · 2026-11-28 · GSM8K numeric evaluation rules — ACCEPTED (P2)
- Evaluate the answer field only. Only the segment after the last explicit marker counts. Exactly one distinct value is required, compared exactly as a Fraction.
- Ambiguous, number-word and unsupported answers are parse failures, reported separately from incorrect answers.
- Numbers are never extracted from reasoning text.

### D-015 · 2026-11-28 · HumanEval program assembly — ACCEPTED (P2)
- Program = official `check_program` order, plus first-fenced-code-block extraction.
- Body and full-definition completions are both accepted.
- `SystemExit` counts as `runtime_error`, never as pass.

### D-016 · 2026-11-28 · Sandbox design and result-channel limits — ACCEPTED (P2)
- No mounts at all; the program arrives on stdin. The image is pinned by digest. Controls are listed in `docs/sandbox_security.md`.
- The nonce-protected result line defends against accidental forgery, not against adversarial code.
- A missing image or daemon raises `SandboxUnavailable`, which is never scored.

### D-017 · 2026-11-28 · Trace schema 0.2.0: hash chain — ACCEPTED (P2, supersedes the D-011 limitation)
- Each event carries `event_hash` (canonical, excluding itself), `prev_event_hash` and `parent_event_hashes`.
- `RunResult` records `trace_sha256` and `trace_head_hash` at commit. The audit verifies chains and file checksums, writes `checksums.sha256`, and on later audits checks that recorded files are unchanged.
- 0.1.0 traces remain readable, with message-hash integrity only. Mixed versions within one trace are rejected.
- **Guarantee:** detects accidental corruption, edits, deletions, and single-event re-hashing (the chain breaks). Replacing a trace with a fully re-hashed forgery is detected only against the separately recorded `trace_sha256` / `trace_head_hash` / `checksums.sha256`.
- **Not authenticity:** anyone with write access to *all* of these files can forge consistently. Signing or HMAC with an out-of-band key would be required for that, and was not done.

### D-018 · 2026-11-28 · Evaluation runs in a worker thread — ACCEPTED (P2)
- The runner calls `evaluate` through `asyncio.to_thread`, so sandbox execution does not block model calls.

### D-019 · 2026-11-28 · HotpotQA success = answer EM; F1 secondary — ACCEPTED (P2)
- A binary success is needed for TSR, McNemar and the other paired analyses. EM matches the official primary metric. F1 is reported for every run.

### D-020 · 2026-11-28 · B1 self-consistency vote rules — ACCEPTED (P3-B03)
- B1 = the single agent sampled k times plus a majority vote (`workflow: self_consistency`). Sample i uses seed `derive_seed(run_seed, "single", i)`, so sample 0 is seed-matched to B0.
- The vote uses a **reference-free answer key**: the evaluator's own normalization (GSM8K numeric value, HotpotQA `normalize_answer`, whitespace-normalized code), injected by the runner. Orchestration still never imports `evaluators`.
- Samples that fail to parse, or have no key, cast no vote but still count against the budget. Ties go to the earliest vote. If nothing is keyable, the first parsed answer is returned unvoted. If nothing parses: `invalid_output`.
- **Limitation:** for HumanEval the key is textual, so equivalent programs with different text split the vote.
- k is a config value. For E0 it is set to B3's **measured** median calls from the smoke run, expected to be 3.

### D-021 · 2026-11-28 · Evaluator infrastructure errors are unscored, not failures — ACCEPTED (P3-B02)
- `SandboxUnavailable` during scoring gives `evaluation = null` plus `evaluation_error`. The trace is committed as usual, so the model output is kept, and the run is never counted as a failure.
- `experiment reevaluate` scores such runs later and appends `ReEvaluation` records to `evaluations.jsonl`. Traces are never modified, and a commit-time score is never overridden.
- Any other evaluator exception is a bug and still aborts the session (completed runs are kept).
- HumanEval scoring is capped at `sandbox_concurrency` containers (default 4). This setting is excluded from the config hash because it does not affect results.

### D-022 · 2026-11-28 · E0 metric definitions frozen before any real-model run — ACCEPTED (P3-B05)
- The definitions are in the docstring of `experiments/metrics.py`: TSR over scored runs, with no-answer runs counted as failures. 95% CI by task-clustered percentile bootstrap (B = 2000, experiment seed). Verifier false acceptance is over scored accepts; false rejection is over rejects whose candidate was scored. Usage is per source and never summed across sources. Latency uses the nearest rank. The clean-qualified subset requires every repetition scored and a success fraction ≥ 2/3. Replay agreement is computed over scored pairs.
- Any change after E0 results exist needs a new `METRICS_VERSION` and a decision entry.

### D-023 · 2026-11-28 · Verifier reject policy is per condition; rejected candidates are scored — ACCEPTED (P3-B02)
- `verifier_reject_policy`: `no_answer` (default, P1 behavior) or `fallback_candidate` (a reject returns the candidate, reason `completed`).
- **E0 uses `no_answer`.** `fallback_candidate` is reserved for E5 (recovery).
- Each run records `verifier_decision` and `candidate_answer`. When the candidate differs from the final answer, it is scored separately (`candidate_evaluation`). That measures false rejection directly instead of offline afterwards.

### D-024 · 2026-11-28 · Config-hash stability for fields added after P2 — ACCEPTED (P3)
- `samples` and `verifier_reject_policy` are left out of the hashed view while at their defaults, and `sandbox_concurrency` is always left out. Existing configs therefore keep their hashes and namespaces. This is tested against the P1 smoke namespace `4a8be566086c`.
- `--backend mock` is part of the hash (`backend_override`), so audit a namespace with the same flag it was run with.

### D-025 · 2026-11-28 · Identity replay sets — ACCEPTED (P3-B04)
- `experiment replay` replays **every** completed run of a chain condition from one edge, with the identity transform and the same run seed, so downstream call seeds match the source. It is planned only once the source condition is complete, which keeps the replay manifest stable. Sources that never reached the edge are listed as skipped.
- Layout: `replays/<sender>-<receiver>.identity.<condition>/`, with the same contracts as the main namespace (atomic traces, append-only status, resume). The audit covers these sets.
- Fault transforms are P4 and are not part of this command.

### D-026 · 2026-11-28 · Versioned prompt sets; v1-draft.1 is unqualified — ACCEPTED (P3-O12)
- An experiment selects a prompt family with `prompt_set` (`agents/base.py` `PROMPT_SETS`). The default `v0` (P1 skeletons) leaves the field out of the hash, so every existing namespace keeps its hash. That is tested on `4a8be566086c` and `70c6016d6e1f`.
- `v1-draft.1` (planner, executor, verifier, single, plus a self_refine draft) has status **unqualified**. No model has been run on it, and it makes no effectiveness claim. The status is recorded in `config.json`.
- For v1+, `prompt_hash` covers the template **and** the per-domain answer-format lines (`answer_formats_<version>.json`, substituted at `<<ANSWER_FORMAT>>`). The system prompt depends only on (spec, domain), and a test enforces this.
- Output contracts are the unchanged P1 message schemas, and the visibility protocol is unchanged. Key order puts reasoning before the answer. The executor prompt neither trusts nor audits the plan, because induced detection belongs to recovery (E5).
- A used version is never edited. Revisions are new versions (`v1-draft.2`…, at most 3 in G03), each logged in `prompts/CHANGELOG.md` with measured evidence. The qualified draft is copied verbatim to `v1` before E0.

### D-027 · 2026-11-28 · E0 B1 scope = self-consistency only; E0 = 720 runs — ACCEPTED (P3-O14)
- E0 = 60 pilot tasks × {B0, B1 self-consistency, B2, B3} × 3 reps = **720 runs** (at most 1,620 calls), as pre-registered in `p3_design.md` 3.4/3.5.
- B1's role is a matched-budget compute control with **no information flow between calls** (D-020). Self-refinement (one agent revising its own candidate) is a different question: does a role-separated verifier beat self-critique at the same budget? That question is informative, but it is a recovery / self-verification comparison.
- The self-refinement prompt is drafted (`self_refine_v1-draft.1`) and contract-tested, but **no workflow uses it**. Adding it as a fifth E0 baseline would make 60 × 5 × 3 = **900 runs** and needs a small `self_refine` workflow plus explicit approval. The default placement is E5.

### D-028 · 2026-11-28 · Output-format policy candidates and decision rule — ACCEPTED (P3-O13; selection deferred)
- `output_policy: strict_json` (**default**, D-009): prompt-only JSON with strict parsing.
- `output_policy: server_json_schema`: in addition, every call sends the role's JSON schema as OpenAI `response_format` (`AgentSpec.response_format()`, keys in contract order, strict). It applies uniformly to every condition and is part of the config hash. `sampling.response_format` cannot be set by hand.
- **Final-answer extraction** (free text plus a `FINAL ANSWER:` line) is *not* a candidate E0 policy. It cannot apply uniformly to the planner and verifier, whose outputs are structured, and using it as a fallback after a JSON failure would be a repair. At most, it may be used as an offline diagnostic on stored single-agent texts.
- No policy repairs or re-asks, so the additional inference cost of repair is 0 by construction and is reported as such.
- `experiment output-format` writes per-call rates from the traces: parse failure (no JSON object), schema violation, empty response, model error, truncation (`finish_reason=length`), and the combination truncated-and-invalid. The rates are broken down by role, domain and condition.
- **Rule (G04, real-model dev subset only):** keep `strict_json` if its invalid-output rate is ≤ 5%. Otherwise switch to `server_json_schema`, if probe P4 shows it is supported, and re-measure both validity and accuracy on the dev subset before choosing. If neither policy reaches ≤ 5%, stop and report. Mock measurements are never evidence.

### D-029 · 2026-11-28 · Draft configs cannot reach a real model — ACCEPTED (P3-O14)
- `draft: true` is allowed for `manifest validate`, `--dry-run` and `--backend mock`. `experiment run`, `resume` and `replay` raise before any client is built or any namespace is created when the backend is not mock. An authorized config is a new, non-draft file with its own hash, and the draft is kept.

### D-030 · 2026-11-28 · Prompt-development split of the pilot — ACCEPTED (P3-O14)
- `data/manifests/pilot_prompt_dev_split.json` (`datasets prompt-dev-split`, seed 42, `p3-prompt-dev-v1`) is outcome-independent. It reads only the pilot manifest IDs. Per dataset it has 6 **prompt_dev** tasks and 14 **heldout_qualification** tasks, and **real_smoke** is 2 tasks ⊂ prompt_dev. In total that is 18 / 42 / 6, and the split is byte-reproducible.
- G03 tuning and G04 format assessment use only prompt_dev. Main-candidate tasks are never used.
- E0 runs all 60 pilot tasks, because the clean-qualified subset is needed on each of them. **The primary E0 qualification metrics are on heldout_qualification** (`experiment metrics --subset heldout_qualification`). All-60 and dev-only metrics are secondary and labelled.
- Configs can select a subset (`tasks.subset_manifest` + `tasks.subset`). The manifest's sha256 enters the config hash.

### D-031 · 2026-12-01 · Pinned serving and sampling for gpu-node-1; max_tokens 768 — ACCEPTED (G01–G02)
- The live server applies the model's `generation_config.json` as default sampling (`temperature 0.7, top_p 0.8, top_k 20, repetition_penalty 1.05`; logged at startup and confirmed by probe P3b). The client previously sent only temperature and top_p, so `top_k` and `repetition_penalty` came from the server and were not recorded anywhere.
- `SamplingConfig` gains optional `top_k` and `repetition_penalty`. They are sent only when set and dropped from the config hash when unset, so every existing namespace keeps its hash (tested). E0-family configs set all four values explicitly, equal to the model's generation_config. The draft "UNVERIFIED" temperature and top_p values are now verified.
- `max_tokens` is **768** (was 1024). With a 4,096-token context, four HotpotQA pilot tasks could overflow at 1024 when the upstream message uses its full budget. At 768, every pilot task fits in the worst case (largest 3,992). The largest measured output in 534 real calls is 318 tokens. Overflow would be an HTTP 400 (`context_length`), never a silent truncation.
- New model config `configs/models/qwen2.5-7b-vllm-node1.yaml` pins revision `a09a35458c702b33eeacc393d103063234e8bc28` (model and tokenizer), float16, vLLM 0.17.1, max_model_len 4096, gpu_memory_utilization 0.80, prefix caching and chunked prefill on. `qwen2.5-7b-vllm.yaml` is kept unchanged.

### D-032 · 2026-12-01 · G03/G04 result: prompt set v1-draft.2 with server_json_schema — ACCEPTED (G03–G04)
- v1-draft.1 on the 18 dev tasks with strict_json: 26.3% invalid (math answer emitted as a JSON number; dropped braces). v1-draft.2 (1 of 3 revisions; CHANGELOG) with strict_json: 5.6% invalid (structural JSON errors in `single`). The same prompts with server_json_schema: **0.0%** invalid, and dev TSR in the same range.
- Under the D-028 rule (strict > 5%, schema supported): **E0 uses `output_policy: server_json_schema` with v1-draft.2**, to be copied verbatim to `v1` (status `qualified`) when G07 is prepared. Repair cost is 0. Constrained decoding applies to every condition equally and is reported as part of the protocol.
- The two unused revisions lapse. Any further prompt change requires a new version and new dev evidence.

### D-033 · 2026-12-01 · LLM-as-a-Verifier recorded for later evaluation; E0 unchanged — ACCEPTED (G06)
- At the user's request, "LLM-as-a-Verifier" (arXiv:2607.05391v2) is recorded as a potentially relevant reference for later adaptive verification and continuous verifier scoring. It has **not** been read or verified here. Its relevance is to be assessed before P6 (literature re-run).
- The E0 protocol (binary verifier decision, B3 as pre-registered) is not modified.

### D-034 · 2026-12-01 · Project renamed to MultiAgentFailBench — ACCEPTED (user request, before G07-B02)
- Display name `AgentFailBench` → `MultiAgentFailBench`; Python package `src/agentfailbench` → `src/multiagentfailbench`; distribution and CLI command `agentfailbench` → `multiagentfailbench`.
- Unchanged: the `AFB_*` environment variables, the git remote, the local folder name, the append-only `docs/block_tracking.jsonl` (historical command lines stay as they were run), and the recorded working-directory path in `docs/progress.md`.
- Config hashes do not depend on the package name. All seven existing namespaces resolve to the same hash after the rename (smoke `4a8be566086c`, smoke_p3 `70c6016d6e1f`, e0_pilot draft `e6bd5e9047fa`, `ca43eb36748c`, `2493fda3c758`, `8a3ea0f24ceb`, `8fc1c1bb0262`), and `audit` passes on p3_smoke_real and smoke_p3. Traces written before the rename record `agentfailbench` in their environment metadata; this is expected and is not an integrity issue.

### D-035 · 2026-12-01 · v1 prompts promoted and E0 configuration frozen — ACCEPTED (G07-B02)
- `v1-draft.2` is copied byte-for-byte to `v1` (status `qualified`) for all five specs and `answer_formats_v1.json`. Only the version identifier (the file names) differs. `AgentSpec.prompt_hash` is equal for every role (planner `5c68047e…`, executor `ad8ecda2…`, verifier `2fef08f1…`, single `80a32368…`, self_refine `5f9a3972…`), enforced by `test_v1_is_byte_identical_to_v1_draft_2`. The drafts and their CHANGELOG rows are kept.
- `configs/models/qwen2.5-7b-vllm-node1-e0.yaml` records every effective serving flag verified in G01 (kv_cache_dtype, prompt-token details, engine core, transformers version, no API key, dev-mode env, start date) so that the E0 hash covers them. `qwen2.5-7b-vllm-node1.yaml` is not edited because it pins the G03–G05 namespaces.
- `configs/experiments/e0_pilot.yaml` (`draft: false`): v1, server_json_schema, D-031 sampling, B0–B3 only (no self-refinement), 60 pilot tasks × 3 reps = 720 runs / ≤1,620 calls, concurrency 8 fixed for the run. Config hash `sha256:99487b39ef44…`, namespace `results/raw/e0_pilot/99487b39ef44`. The draft is unchanged. The 18/42 split is applied at analysis time (D-030).
- This freezes E0 qualification only. It is not the P6 research freeze.

### D-036 · 2026-12-01 · E0 verifier result recorded as a diagnostic; E0 protocol unchanged — ACCEPTED (G08)
- In E0 (held-out), B3 TSR .690 < B2 .794 (paired −.103 [−.175, −.032]). Both use the same planner and executor, and B3's candidate accuracy equals B2's TSR (.794). The verifier never rejected (0/180). It chose `revise` in 48% of held-out runs. Of correct candidates, 17 were turned incorrect, and 4 incorrect candidates were corrected. False acceptance was 13.8% (9/65). False rejection is undefined (no rejects).
- This is a qualification observation about this model, prompt and contract (the verifier may emit an answer). It is not main-study evidence, and it does not change E0, which is frozen.
- For P4 planning: injected-fault effects on B3 must be measured against the clean `revise` degradation rate, not against zero. Whether the verifier's contract (answer-emitting `revise`) is the right baseline design is a P4/P6 question, to be considered together with D-033 (LLM-as-a-Verifier, continuous scores), and **not** resolved by tuning on E0 outcomes.
- Seed-matched identity replay noise floor: success agreement .989 (2/180 flips, both GSM8K) and identical final answers .978. Matched seeds do not guarantee identical outputs.

### D-037 · 2026-12-01 · Docker probe false negative; sandbox validated directly — ACCEPTED (G07-B03)
- Since G07, `docker_available()` (`docker image inspect <name>@<digest>`) returns False for the pinned sandbox image, although `docker images` lists it with the pinned digest and `docker run --pull never` with the same reference succeeds. It worked in G06 under the same daemon process, and the cause is undetermined. As a result, the 14 `pytest -m docker` tests are skipped (214 passed, 14 skipped).
- Scoring does not use the probe. `validate-humaneval` passed 164/164 canonical and 0/164 stubs immediately before E0, and E0 had 0 sandbox infrastructure errors.
- Follow-up (P4 prep, not done here): make the probe fall back to `docker run --pull never … true`, and re-run `pytest -m docker`.

### D-038 · 2026-12-01 · P4 fault protocol v1 frozen (F1, F2, P0 placebo; L1/L2; S1/S2) — ACCEPTED (P4-B02)
- Binding definitions are in `docs/p4_fault_protocol.md`, frozen before any injected branch ran. Only F1 Information Loss and F2 Factual Corruption are implemented, at L1 planner→executor and L2 executor→verifier, with operator-specific S1 and S2. F3–F5, S3 and a paraphrase placebo are not implemented.
- Operators are reference-free and deterministic (`injection/`, guarded by the isolation test). Semantic validity is decided by an evaluator-side validator using hidden references, and the sandbox for HumanEval; no LLM judge is involved. Candidates are tried in seed order and the first valid one is used. Rejected candidates are counted as invalid mutations. Selection never depends on any downstream outcome.
- Excluded, and never forced: HumanEval F1 at L1 and L2, and HumanEval F2 at L2. HumanEval F2 at L1 is limited to docstring-example outputs restated in the plan.
- The placebo changes whitespace **inside** strings. Agents receive canonical JSON, so a JSON-level whitespace or key-order placebo would be identical to the identity control.
- P4 runs in its own namespace. The E0 namespace is read-only and pinned by hash. Model, prompts, sampling, output policy, workflow and limits are inherited unchanged.

### D-039 · 2026-12-01 · D-033 status: paper not available in this workspace; still unread — ACCEPTED (P4)
- The P4 authorization asks to update D-033 "using the actual uploaded paper" (LLM-as-a-Verifier: A General-Purpose Verification Framework, arXiv:2607.05391v2). **No copy of the paper was provided** in this session or found in the workspace, so nothing was read. It was not downloaded, because no download was authorized. D-033 therefore still reads "not read; not verified", and no claim about its content is made anywhere.
- Recorded for the pre-P6 literature re-run. Sections to review once the paper is supplied: fine-grained reward estimation; verification scaling; repeated evaluation; criteria decomposition; progress estimation; dense rewards for RL; Appendix A (limitations and future work).
- Candidate extensions, not implemented in P4, with the E0 verifier unchanged:
  - a non-rewriting continuous verifier (detection-only score, no answer emission);
  - confidence-based selective verification;
  - adaptive verification-budget allocation;
  - failure-aware dense reward for recovery policies.
- **Candidate E5 protocol (needs a separate protocol and authorization):** same planner/executor and sources; compare (a) the original rewriting verifier (E0 contract), (b) a detection-only verifier (accept/reject, never emits an answer), and (c) a continuous-score verifier (score in [0, 1], thresholds fixed before outcomes). Endpoints:
  - clean verifier-induced degradation and correction rates (P4 definitions);
  - detection of P4-validated injected faults;
  - false acceptance and false rejection under both denominators;
  - cost per run.

### D-037a · 2026-12-01 · Docker probe false negative: root cause found and fixed — ACCEPTED (P4-B01)
- **Root cause:** Docker Desktop **Resource Saver**. After 5 min idle, the backend stops the Linux VM (`com.docker.backend.idle … VM stopped`). While the VM is stopped, `docker image inspect` is answered "No such image" by Docker Desktop and does **not** wake the VM, whereas `docker run` does wake it.
  - Timeline from the Docker Desktop logs: the VM ran during G06 (stopped 03:16:50 UTC) and stayed stopped until 12:31:53, when `validate-humaneval` (`docker run`) woke it. The G07-B01 test run at 12:23 therefore saw a false negative. The image, digest, platform, context and test configuration were never at fault.
  - **Reproduced deterministically** at 23:02:55: after the VM stopped, inspect failed 3/3 and the VM stayed stopped; `docker run --pull never` succeeded; inspect then passed 2/2.
- **Fix** (`evaluators/sandbox.py::docker_available`): if inspect fails, run one real sandbox canary through `run_program` (same hardened flags, pinned digest, `--pull never`), then require inspect to succeed. This is stricter than before (it actually executes the pinned image), never pulls, and leaves scoring unchanged. Five offline unit tests are in `tests/unit/test_sandbox_probe.py`.
- **Regression**, run right after a Resource Saver stop (old inspect rc=1 at 23:08:06): `make test` **261 passed, 0 skipped**; `pytest -m docker` **14/14 passed**. The probe woke the VM (23:08:07).
- The G07 direct validation evidence stands: canonical HumanEval 164/164; E0 sandbox infrastructure failures 0.

### D-040 · 2026-12-02 · P4 pilot recorded as operator validation; G4 PASS — ACCEPTED (P4-B06)
- The development-only pilot (18 `prompt_dev` sources, 145 branches, 216 calls) validates F1/F2 operators. Its effect estimates are **not** confirmatory, and the held-out and main-candidate tasks remain unused.
- F2 faults are observable (signature in 19/40) and degrade paired outcomes (identity better 12, injected better 2, equal 26).
- F1 under full task context is mostly neutralised by re-derivation and is **not reliably measurable** (signature 2/33). The whitespace placebo is not inert at L1 (5/18 answer-text changes, 1/18 success flips).
- Carried to P5 as proposals only, each needing a protocol revision and authorization:
  - a restricted-context F1 variant;
  - a repair-outcome category in the propagation taxonomy;
  - placebo replicates;
  - type-constrained QA distractors;
  - a sentence-splitter abbreviation guard;
  - a mutation-testing validator before HumanEval F2 L2.
- The candidate research questions from the P4 authorization are recorded for P5 planning:
  1. distinguishing injected faults from natural errors;
  2. downstream prevention of propagation;
  3. verification-introduced errors;
  4. selective, resource-constrained recovery that avoids modifying correct answers.

  Direction C remains the primary direction.

### D-041 · 2026-12-02 · Fault protocol v2 frozen (context 2×2, typed QA distractors, taxonomy v2, placebo variants) — ACCEPTED (P5-B01)
- `docs/p5_fault_protocol_v2.md` (`p5-fault-protocol-v2`) was frozen before any v2 branch ran. v1 and all P4 results are preserved, and the v1 code path stays byte-compatible.
- **Restricted context** is a diagnostic intervention on the executor's TASK section only: the GSM8K question sentence, or the HotpotQA question line. The planner and verifier keep the full task, and **prompts are unchanged**. The full context remains the primary setting.
- v2 fault domains are GSM8K and HotpotQA. HumanEval stays in the benchmark but is outside the v2 fault matrix.
- The pilot uses E0 source repetitions 0–2 of the 12 GSM8K and HotpotQA dev tasks: 36 sources, at most 720 branches and 1,152 calls.

### D-042 · 2026-12-02 · D-033 updated: LLM-as-a-Verifier read and tagged — ACCEPTED (P5-B06)
- **Retrieval:** arXiv:2607.05391v2 was retrieved under the P5 authorization. I inspected the PDF directly: pp. 1–6 (abstract, §1–§3, Eq. 3.1–3.2, PPT), pp. 11–16 (§5.2–§9) and pp. 24–26 (Appendix A, B.1). §4's in-text numbers came via the retrieval agent's HTML reading, so they are [PFT]; Fig. 4 was read directly. Pp. 7–10 and 17–23 were not inspected directly.
- **Content [FT]:**
  - A training-free **continuous** verifier: the expectation over score-token probabilities, from a pairwise prompt, with Bradley–Terry preferences.
  - Budgeted best-of-N selection (PPT, O(Nk)).
  - Scaling over granularity, repetitions and criteria; a progress proxy (VOC); dense single-turn RL rewards.
  - Appendix A lists logit access, non-exhaustive axes, **adaptive uncertainty-guided compute (future work)** and **multi-turn RL (future work)**.
  - The paper has **no** answer-rewriting verifier, multi-agent propagation, fault injection or recovery policy.
- **Relevance:** a scoring primitive for detection-only, continuous and selective-revision verifier arms. The candidate E5 is in `docs/p5_verifier_extension_design.md`. Nothing is implemented, and the E0 verifier is unchanged.
- **Novelty:** no novelty claim is made from the paper's future-work list. A broader search is required before P6.

### D-043 · 2026-12-02 · P5 pilot v2 findings recorded as development diagnostics — ACCEPTED (P5-B06)
- **Data:** 605 branches and 958 calls on 12 dev tasks × 3 reps; P4 and P5 are not pooled.
- **Placebo:** whitespace placebos change correctness in .099 [.036, .175] of branches (net ≈ 0), while seed-matched identity replay reproduces E0 in 36/36. The **placebo, not identity replay, is the noise floor**; main-study estimands are placebo-adjusted.
- **F2:** F2 at L2 degrades success (S2 net +.30 [.07, .57]; S1 +.15 [.00, .33]). F2 at L1 full is smaller (+.07, +.11; CIs include 0).
- **F1:** no detectable effect under full context (Δ_full ≈ 0). The executor re-derives the deleted unit (correct recovery 33/48). Under restricted context, Δ_restricted = +.32 [.06, .63] and the interaction is +.32 [.09, .55]; 43/44 matched mutations.
- **F1's role:** a secondary robustness estimand (full context) and a diagnostic secondary (2×2). **Not a primary hypothesis.** This reconsideration is required by the authorization when F1 is behaviourally weak.
- **Taxonomy v2 coverage:** .947 (13/245 indeterminate). "Recovery attempted, still wrong" separates 6 of 27 F2-L2-S2 outcomes that v1 would have called unrelated.
- **Verifier:** clean-branch verifier-induced degradation is still present (3/24 per identity cell), consistent with D-036.
- **Interrupted session:** 01:12:21 UTC, interrupted by the user. Resumed missing branches only, with the same hash. Counter reconciliation is 965 = 958 recorded + 7 in-flight. That session's monitoring gap is documented.

### D-044 · 2026-12-02 · Candidate main-study manifest (requires P6 review) — ACCEPTED as CANDIDATE (P5-B05)
- **Files:** `data/manifests/main_study_candidate_v2.json`, `data/manifests/main_candidate_v2_fault_subset.json` (all 200 GSM8K and HotpotQA main-candidate IDs, outcome-independent), `configs/experiments/main_candidate_sources.draft.yaml` (draft) and `configs/injection/main_candidate_v2.draft.yaml`.
- **Design:**
  - Primary: H1 (F2 at L2) and H2 (F2 at L1, full context), placebo-adjusted, Holm over 2.
  - 200 tasks × 3 source reps; ≈ 10.1K branches; ≈ 17.8K calls.
  - Power ≥ .82 at Δ = .10 under the pilot ICC. A Δ of .05 is not detectable with the available tasks.
- **Validation:** offline, 16/16 checks; real backends refused.
- **Not done:** no main-task inference and no freeze. P6 must review and re-hash it as non-draft.

### D-045 · 2026-12-02 · G5 status re-verified at P6 start — ACCEPTED (P6-B01)
- **Status:** G5 is formally passed:
  - tag `p5-g5-pass` on `def7d46`; working tree clean;
  - 301 tests passed, 0 skipped; Docker 14/14;
  - audits ok for E0, P4 and P5 (real and mock);
  - 3,759 raw files byte-identical before and after the audits;
  - no main-task outputs.
- **Environment note:** `make test` cannot spawn `pytest`, because the `.venv` shebangs point to the pre-rename path. `uv run python -m pytest` is used instead. The venv was not rebuilt.

### D-046 · 2026-12-02 · P6 literature and novelty update — ACCEPTED (P6-B02)
- **Scope:** 19 papers read through retrieval agents (tags in `docs/p6_literature_update.md`).
- **Now established, used as method and not claimed:**
  - paired message-level fault injection in planner→worker→verifier chains, with task-clustered bootstrap, sign-flip tests and Holm (arXiv:2610.15459);
  - corrupted upstream messages overriding correct answers on HotpotQA (2609.36855);
  - deterministic programmatic injection (AgentChaos, ASE '26);
  - harmful self-correction and gated correction (DISC, SeVRA);
  - single-agent budget-aware selective verification with harmful-flip accounting (SeVRA, AVA).
- **Candidate gaps (G1–G4 in `docs/p6_novelty_review.md`):**
  - a placebo reference arm for message faults;
  - reference-validated, type-matched typed-field corruption;
  - a within-chain location contrast with verifier degradation on clean and faulted branches;
  - MAS budget-constrained recovery with measured costs (future E5/E6). Any recovery claim must beat a tuned initial-budget baseline (SeVRA).
- **Venues:** MAST and MultiAgentBench venues are not stated on arXiv; confirm them before citing.

### D-047 · 2026-12-02 · Frozen primary estimand: direct fault-vs-placebo contrast at task level — ACCEPTED (P6-B03)
- **Primaries:**
  - **H1:** F2 at L2.
  - **H2:** F2 at L1 full.
- **Estimand:** for each, the task mean of (placebo-arm success − fault success). The placebo arm is the mean over scored P0a/b/c at the same source and location.
- **Inference:** two-sided sign-flip test on task means (100,000 draws); task bootstrap CI (B = 10,000); Holm over 2.
- **Decision rule:** supported iff Holm p < .05 and the estimate is > 0.
- **Separate reporting:** clean-vs-fault and clean-vs-placebo are reported separately and never subtracted.
- **What it supersedes:** the P5 "placebo-adjusted" formulation, including its independent-arm variance model and its Holm over 3.
- **F1:** key secondary S1 is the context interaction at its own α. Restriction-induced (C00 − C10) and injection-induced degradation are reported separately.
- **Interpretation recorded:** the authorization wording "executor-to-verifier" for both primaries was read as D-044's H1/H2. A v1.1 is needed before execution if two L2 hypotheses were intended.

### D-048 · 2026-12-02 · Power and resource review — ACCEPTED (P6-B04)
- **Method:** task-level σ_T at R = 3 from the dev pilot, with uncertainty propagated through χ² bounds, bootstrap, ×1.25 inflation and 0–10% task loss.
- **MDE (80%, α′ = .025):** H1 .069–.116; H2 .068–.122. Δ = .05 is not reliably detectable (power ≤ .52). The P5 ".82" is not used.
- **Resources:**
  - 600 source runs (≤ 1,800 calls) + ≈ 10,083 branches (≈ 15,967 calls) = ≈ 17,767 calls; ceiling 21,000.
  - 17.7 M input / 1.3 M output tokens; 75–121 GPU minutes.
- **Stop rule:** P5's "+25% of expected calls" rule is replaced by plan-time and run-time stop rules, because its 22,208 threshold lay above the ceiling.

### D-049 · 2026-12-02 · Execution approval gate separate from `draft` — ACCEPTED (P6-B05)
- **New flag:** `requires_execution_approval` on experiment and v2 injection configs. It is hash-neutral at its default, so all historical hashes are unchanged (verified).
- **Gate:** real backends are refused unless `approvals/execution/<name>_<hash12>.json` names the exact config and its full hash, the approver, the time and the authorization. The check runs in `runner.ensure_execution_authorized` and in both injection engines, before any namespace is created. Mock runs and dry runs are not gated.
- **Use:** frozen configs are non-draft and gated. Approval records are created only under an explicit P7 authorization. None exists at freeze time.

### D-050 · 2026-12-02 · Research freeze `main-study-v1` (local preregistration) — ACCEPTED (P6-B05/B06)
- **Package:** `docs/p6_preregistration.md` v1.0; `data/manifests/main_study_v1.json`; task subset; historical digests; `main_study_v1.sha256` (37 files); analysis plan; frozen configs (sources `sha256:810042c8…`, injection `sha256:6f6e9164…`).
- **Preserved unchanged:** the P5 candidate and draft files.
- **Not deposited externally:** no external preregistration claim may be made.
- **Validation:** G6 PASS (`docs/p6_g6_report.md`), 35/35 freeze checks.

### D-051 · 2026-12-02 · P7 executed under the frozen protocol; G7 PASS — ACCEPTED (P7-B07)
- **Execution:** authorized by the overnight P7–P9 authorization. Approval records are bound to the frozen hashes. gpu-node-1 passed preflight (same serving process, revision a09a3545, vLLM 0.17.1).
- **Scale:** 600 sources + 10,019 branches, 17,677 calls (ceiling 21,000). All traffic was clean, nothing was unscored, and all audits passed.
- **Confirmatory results** (frozen plan, unmodified):
  - **H1** supported: .157 [.112, .202], Holm p = 2e-5.
  - **H2** supported: .070 [.031, .109], Holm p = 6.6e-4.
  - **Key secondary S1:** interaction .266 [.193, .341], with clean restriction cost .000.
- **Nulls:** F1 under full context; HotpotQA effects are small; clean − placebo ≈ 0.
- **Not claimed:** the location and domain differences are descriptive.

### D-052 · 2026-12-02 · Source-phase traffic wrapper and preflight — ACCEPTED (P7-B03)
- **Why:** `experiment run` has no built-in traffic monitor.
- **What:** `scripts/p7_run_sources.py` adds a serving preflight (version, model ID, `max_model_len`), positive idle start-up, and counter-delta reconciliation. Run semantics and config are unchanged. P8 reuses it, with logs routed to `results/tables/p8`.

### D-053 · 2026-12-02 · venv entry points repaired — ACCEPTED (P7-B02)
- `uv sync --reinstall --offline` was run from the unchanged `uv.lock`. `make test` works again.

### D-054 · 2026-12-02 · P8 exploratory design, split and harness — ACCEPTED (P8-B00)
- **Plan:** `docs/p8_plan.md` was fixed and committed before any P8 call.
- **Split:** `p8_dev` and `p8_eval`, 50 + 50 tasks per domain, disjoint from pilot and main.
- **Prompts:** exploratory prompt set `v1-p8x` (v1 role hashes unchanged), plus P8 prompts for detection-only verification and logprob scoring.
- **Harness:**
  - fresh-seed recovery actions (REVERIFY, RETRY);
  - REPLAN = an independent B3 repetition;
  - source-seed controls: identity, P0a, and P0d (line break), with P0d defined outside the frozen operators.
- **ML:** ephemeral scikit-learn; XGBoost unavailable.
- **Boundary:** no training or tuning on P7 data.

### D-055 · 2026-12-02 · P8 results recorded as exploratory; G8 PASS — ACCEPTED (P8-B07)
- **Calls:** 10,390 (ceiling 15,000). All sessions were traffic-clean and all namespaces complete.
- **Verifier:** the rewriting verifier lowers accuracy vs no verifier (.540 vs .655 on eval). Detection-only and continuous scores do not help, and they are poorly calibrated.
- **Topology:** single and SC3 beat every multi-role chain.
- **Recovery:** the risk-aware selective policy gains +.06 [.02, .10] at B2, mostly by avoiding damage. The oracle reaches .775.
- **Prediction:** damage is not predictable (AUROC ≈ .5).
- **Placebo:** placebo churn is .11–.18 against identity .003–.015. It is symmetric, and the P7 conclusions are invariant to the reference arm.
- **Status:** all of the above is exploratory, for one model and one prompt family.

### D-056 · 2026-12-02 · Live cross-model validation BLOCKED — ACCEPTED (P9-B01)
- gpu-node-1 holds only Qwen2.5-7B-Instruct (plus an embedding model). Downloads, gpu-node-2, Bedrock and paid APIs are excluded.
- A design and a manifest draft are in `docs/p9_cross_model_design.md`. No cross-model evidence exists.

### D-057 · 2026-12-02 · P9 consolidation; G9 PASS with cross-model validation BLOCKED — ACCEPTED (P9-B06)
- **G9 criteria:** fixed in `docs/p9_plan.md` at the start of P9 consolidation. Live cross-model validation is applicable only if an alternative model is available locally. It was not (D-056), so it is reported as BLOCKED in every summary, and no cross-model claim is made.
- **Paper:** draft `paper/multiagentfail_draft.md`, title revised to the findings. 42/42 numeric claims machine-checked. Figures and tables are generated from audited files only.
- **Claims removed or qualified:** see `docs/p9_statistical_review.md` §3. In particular, the placebo did not change the conclusions, alternative verifiers did not help, and recovery damage was not predictable.
- **Tracked records file:** `results/tables/p7/records/p5_analysis.json` (6.5 MB) stays in git. It is a derived branch-level table (no traces, references or secrets) needed to re-run the frozen analysis without raw traces. It has been tracked since the G7 commit.
- **Fixes:** `p8_analysis.py` (P7 identity-replay agreement split by location and context) and `p9_figures.py` (deduplicated frontier labels). Both outputs were regenerated and checksummed.

### D-058 · 2026-12-02 · P10 setup: gpu-node-2 Mistral server, protocol freeze, wired network — ACCEPTED (P10-B01)
- **gpu-node-2 server:** it was not running. With the user's explicit approval, it was started using the exact command in the deployment guide (`taixingbi/vllm-serving-wired`, gpu-node-2) plus `HF_HUB_OFFLINE=1`. Nothing was downloaded or reconfigured, and the server is left running.
- **Engine versions:** node 2 runs vLLM 0.34.0 and node 1 runs 0.17.1. This is a recorded confound for cross-model contrasts.
- **Network:** P10 uses the dedicated wired network (RTT under 1 ms). P7–P9 had used the Wi-Fi address from the SSH config. Endpoints stay in environment variables only.
- **Protocol:** `docs/p10_protocol.md`.
  - The Mistral replication configs are the frozen P7 configs with only the model replaced, and they are approval-gated.
  - New P10 split, disjoint from pilot, main and P8.
  - Strengthened prompts in new prompt sets (`v1-p10{v,pe,both}-sN`); v1 files are unchanged.
  - Branch-runner `execution_model` override and signals `kinds` parameter; both are hash-neutral for P8.
  - `p_yes` handles SentencePiece "▁" tokens. Stored P8 values are unaffected.
- **Mistral qualification:** v1 prompts plus `server_json_schema`, invalid output 1.85% (passes the frozen 5% rule).

### D-059 · 2026-12-02 · P10-B04 prompts frozen on p10_prompt_dev — ACCEPTED (P10-B04)
- **Dev set:** 40 p10_dev tasks, R = 1.
- **Revision s1** (verifier and planner/executor): did not reduce verifier harm (C→I .25 / .30 vs .21 original).
- **Revision s2** (verifier only): restate the exact question, revise only with quoted contradicting evidence. On dev: C→I .14 / .13; verifier effect −.025 / −.075 vs −.10 original.
- **Frozen arms:**

  | Arm | Prompt set |
  |---|---|
  | V | `v1-p10v-s2` |
  | PE | `v1-p10pe-s1` |
  | BOTH | `v1-p10both-s2` (planner/executor s1 + verifier s2) |

- **Spend:** dev calls 600 (cap 600).
- **Evaluation:** no p10_eval run happened before the freeze. Eval configs are `p10_eval_{v,pe,both}_frozen`, seed-matched to `p10_qwen_b3`.

### D-060 · 2026-12-02 · Pilot design adjusted after the B05 feasibility review — ACCEPTED (P10-B05)
- **Review data:** B05, on P8-split data (P8 dev/eval; disjoint from the P10 pilot tasks).
- **Signals that are informative for executor-vs-verifier selection** (dev rule, CI excluding 0): only agreement with a **same-model independent resample** (Qwen single; AUROC .85–.87 for "verifier correct" among one-correct disagreements). Mistral independent solving, logprob scores and detection-only confidence did not qualify.
- **Pilot change:**
  - Add the Qwen independent single on `p10_dev` (`p10_single_dev`, 200 calls). The `p10_eval` resample comes from the B04 baseline `p10_single` (attributed to B04).
  - Pilot policies are extended with resample-based selection.
- **Unchanged pilot components:** REVERIFY, RETRY, REPLAN, Mistral independent solve, Mistral verifier, logprob scores.
- **Pilot budget:** 4,800 ≤ 5,000. This is the sum of:
  - B3 dev reps 0–1 and REPLAN reps 2–3: 1,800;
  - recovery branches: 1,200;
  - scores: 800;
  - Mistral independent solve: 400;
  - Mistral verifier: 400;
  - Qwen dev resample: 200.
- **No leakage:** the pilot is evaluated on `p10_eval`, which is disjoint from every review dataset.

### D-061 · 2026-12-02 · P10 complete; G10 PASS; P11 design only — ACCEPTED (P10-B08)
- **Mistral replication** (frozen plan unchanged): H1 .109 [.073, .147] and H2 .122 [.086, .158] replicate; S1 interaction .125 [.038, .211] replicates. Location ordering, domain pattern and L2-S1 do not replicate (descriptive).
- **Heterogeneous verification:** helps only strong-checks-weak (+.055 [−.005, .115]). Weak-checks-strong −.32.
- **Strengthened verifier prompt:** harm removed (−.010 [−.060, .040]) but no net benefit, so verifier harm is prompt-specific.
- **Pilot:** selection among {executor, verifier, same-model resample} beats no verifier by +.060 [.020, .100] at +2 calls, mostly due to the resample (post-hoc ablation +.035 n.s.). Generated recovery actions are harmful. No sequential RL; constrained contextual bandit recommended.
- **Window extension:** the remaining CPU work ran after the 8-hour window under the user's explicit extension. No model calls after 10:11 AM ET.
- **P9 claim-check result:** accidentally overwritten by a re-run, then restored from `p9-g9-pass`. P10 checks write to `results/tables/p10/`.
- **P11 (Adaptive Multi-Tier Verification):** design only (`docs/p11_design_adaptive_multitier_verification.md`); not implemented or executed.

### D-062 · 2026-12-02 · P11 protocol frozen (`p11-protocol-v1`) — ACCEPTED (P11-B01)
- **Scope:** a new, separate study. P0–P10 are unchanged.
- **Split:** P11 split of 500 tasks (dev 200 / eval 300), disjoint from all prior task IDs.
- **Primaries:**
  - **H11-1:** AMTV-sep vs budget-matched adaptive self-consistency.
  - **H11-2:** damage of B4 vs AMTV.
  - **H11-3:** placebo-controlled F2 degradation, B4 vs AMTV.
  - Holm over the three.
- **Strong verifiers:** non-rewriting SV1 (discrete), SV2 (score-token expectation, LLM-as-a-Verifier style) and SV3 (multi-criteria), with order counterbalancing. The frozen strong verifier is chosen on dev.
- **Controller:** deterministic; selects only existing candidates.
- **Failure injection:** L1/L2 use the protocol-v2 operators. L3 mutates only the strong verifier's copy. L4 is an offline control-plane simulation (labelled). L5 is not applicable.
- **Threshold rules** are frozen now; their values are fixed on dev in B06.
- **Literature:** SELENE could not be found and is not cited.

### D-063 · 2026-12-02 · AMTV reference architecture and branch prompt-set override — ACCEPTED (P11-B02)
- **Package:** `amtv/` implements the ten interfaces.
- **Invariants:** no rewriting, preserved immutable candidates, independent resamples, no oracle inputs, hard budgets, order counterbalancing.
- **Branch-runner override:** `execution_prompt_set` lets B5 (strengthened verifier) run on the identical frozen candidate. It is hash-neutral when unset (P8/P10 hashes verified unchanged).

### D-065 · 2026-12-02 · Traffic residual −1 in b5_qwen is a server-rejected request, not background traffic — ACCEPTED (P11-B05)
- **Observation:** for `p11_b5_qwen/553e3733fe92` the monitor reported `counter_delta` 499 against 500 own agent calls (`clean: false`, residual −1).
- **Cause:** run `p8b_52feef3491e2ba0e` sent a strengthened-verifier prompt that exceeded `max_model_len`. vLLM rejected it (`context_length`), so it never counted as a successful request. The runner still counts the attempt as one agent call. The sum of `server_reported_calls` is 499, which equals the counter delta.
- **Rule:** a negative residual exactly matched by server-rejected requests is reconciled. A positive residual (foreign traffic) is still a stop condition. The run is kept as `model_failure` and scored as a B5 failure. Nothing is re-run.

### D-066 · 2026-12-03 · Per-model, write-once threshold freeze — ACCEPTED (P11-B04)
- `p11_analysis.py --stage freeze` now freezes each model separately. A model is frozen only once **all** of its dev strong-verifier jobs are logged. It is never rewritten afterwards, and the file hash is recomputed when a model is added.
- **Why:** the Qwen dev logs finished about 30 min before the Mistral ones. Freezing per model lets node 1 start the Qwen-dependent jobs (heterogeneous SV, live pilot, injected SV) without waiting.
- **Unchanged:** the selection rules (protocol §5 and §7), the use of dev data only, and the rule that each model's thresholds are fixed before any eval analysis of that model.
- **Qwen frozen at 2026-12-03T00:22:02Z:**
  - frozen SV variant: SV3 (dev one-correct accuracy SV1 .639, SV2 .639, SV3 .656; light rule .443);
  - qualified over the light rule;
  - τ not applicable;
  - ASC k_max 5.

### D-067 · 2026-12-03 · Mistral injection: structural applicability filter for sources that never reached an edge — ACCEPTED (P11-B07)
- **Problem:** `experiment inject` for `inj_mistral_eval` stopped while planning (`run_092f74c496b1a03a: edge ('planner','executor') never reached`). The engine plans all 9 cells for each source run and raises an error if any edge is missing.
- **Affected sources (2 of 300):**
  - `gsm8k_test_000330`: the planner hit the length limit, so neither L1 nor L2 was reached.
  - `hotpotqa_validation_5abbdd6955429931dba145b5`: the executor hit the length limit, so L2 was not reached.
- **Fix:** a new subset manifest `data/manifests/p11_inj_mistral_eval.json` (`p11_eval_edge_reached`, 298 tasks) excludes these two. The exclusion uses trace structure only and never correctness. This is the same rule that `experiment replay` applies to sources that never reached the edge (D-0xx).
- **Not chosen:** the engine was **not** changed. Adding a skipped-sources field would alter the serialized manifest of frozen P7/P10 injection namespaces.
- **Effect:** the config hash of `configs/p11/inj_mistral_eval.yaml` changes. The failed attempt made no model calls and wrote no branch results.
- **Context window:** Mistral's `max_model_len` is 4,096. The dry-run context check reports `feasible: false` (worst prompt about 3.4K tokens plus 768 output tokens). Any branch rejected for `context_length` is recorded as a model failure, and its traffic residual is reconciled as in D-065.

### D-068 · 2026-12-03 · B06 live pilot: two aborted attempts before the clean run — ACCEPTED (P11-B06)
- **Attempt 1** (00:25Z): a deadlock. The sync controllers ran on the default executor (`asyncio.to_thread`) and blocked waiting for model runs. Those runs then needed the same executor to score (`Scorer` → `asyncio.to_thread`), and all 14 workers were already waiting.
  - 14 model calls completed and were counted by the server. No run was committed, because no trace reached `finish_run`.
  - The process was stopped. Partial files and the stale lock are archived in `aborted_20261203T003108Z/`.
- **Attempt 2** (00:32Z): failed instantly with 0 calls. The new executor variable shadowed the `pool` records dict. The files are archived in `aborted_20261203T003213Z/`.
- **Fix:** the controllers now run on a dedicated `ThreadPoolExecutor` (`ctl_pool`).
- **Attempt 3** (00:32:47–00:33:27Z) is the reported pilot:
  - 40 tasks; 65 calls (43 generation + 22 strong verifier);
  - counter delta 65 = own calls; controller extra calls = own calls;
  - offline replay mismatches 0; budget respected (max 4 of 9); controller hash chain valid (131 events).
- **Pilot calls in total:** 437 (injection pilot) + 14 (aborted) + 65 = **516**, under the 4,000 pilot limit.
- The three attempts used the same planned runs and seeds. Attempt 3 is the first and only committed execution of those runs.

### D-069 · 2026-12-03 · Eval-stage analysis additions after debug runs (primaries, thresholds and baselines unchanged) — ACCEPTED (P11-B08)
- **Debug runs:** the eval stage was run twice on Qwen data and the Mistral non-injection data to debug the analysis and figure code, writing to scratch only. This happened after every threshold was frozen (D-066). The frozen file, the hypotheses, the policy definitions and the primary tests were **not** changed.
- **Added descriptive or exploratory outputs, with no effect on any primary:**
  1. **L3 clean comparator:** for the same escalating tasks, the clean strong-verifier decision and the paired faulted-minus-clean difference. Without it, L3 has no baseline (protocol §8 asks for the effect of the copy-only fault).
  2. **Secondary paired comparisons:** 10 pre-listed contrasts per model, labelled exploratory, uncorrected, with 20,000 sign flips. The list covers every mandatory baseline contrast and the matched-call contrast, independent of the observed signs.
- **Disclosure:** the observed secondary pattern (the SV tier adds about 0 over a third sample) was visible in the debug output before the list was written. The list is the complete set of baseline contrasts, not a selection, and is reported in full.

### D-070 · 2026-12-03 · P11 derived record and job files are not committed — ACCEPTED (P11-B10)
- **What is excluded:** `results/tables/p11/jobs_*.jsonl`, `*records*.json` and queue `*.out` logs, about 30 MB in total. These files contain task inputs and agent-visible candidate views.
- **Why:** CLAUDE.md forbids committing large data and traces. The files can be regenerated deterministically from `results/raw`, which is git-ignored, using the P11 scripts.
- **Integrity:** their SHA-256 hashes are recorded in `results/tables/p11/p11_checksums.sha256`.
- **What is committed:** the analysis, report, audit and threshold JSON files, which hold no task text.
- **Addendum (timing):**
  - The B03 light-verification descriptives, including eval agreement and AUROC for the fixed key-match rule, were computed at about 2026-12-03T00:06Z, **before** the Qwen freeze at 00:22Z. The light rule has no tunable parameter, and the freeze rules (§5, §7) read only dev strong-verifier logs and dev pools. Those eval numbers therefore could not influence any frozen choice. The timing is disclosed for completeness.
  - No eval policy accuracy was computed before the freezes.

### D-071 · 2026-12-03 · Repository framed as a platform with a paper portfolio — PROPOSED
- **What:** the evidence from P6–P11 is assigned to separate papers (A handoff faults, B harmful verification, C budgeted recovery / negative result, D platform, E follow-up design) in `papers/portfolio.yaml`, explained in `docs/paper_portfolio.md`.
- **Rules:** each claim has exactly one home paper; confirmatory status stays with the protocol that tested it; shared runs are disclosed. `tests/research/test_portfolio.py` enforces one home per claim and that all listed evidence exists.
- **Not changed:** `paper/` drafts and figures, frozen manifests, protocols, results and tags. No new runs.
- **Open:** owner approval of the split and the paper priority order.

### D-072 · 2026-12-03 · P12 owner authorization: root credentials, no monetary ceiling — ACCEPTED (P12-B01)
- **Authorization:** the owner explicitly authorized the default AWS **root** credentials of their personal account, overriding the P12 brief's non-root restriction. Region us-east-1. No fixed monetary or call ceiling. All five Bedrock models (Gemma included). 572 local GPU calls on gpu-node-2 for the matched-pair Mistral-7B verifier baseline.
- **Controls kept:**
  - credentials are never read, logged or stored, and only the identity *type* is checked;
  - no IAM, quota, billing or infrastructure change;
  - every attempt is ledgered and costed.
- **Runaway guard:** the runner still needs a ceiling value, so the approval file (`approvals/execution/p12_bedrock_budget.json`) sets $400 / 30,000 calls, about 10× the planned worst case. It is a bug guard, not a budget. Experiments are not reduced for cost.
- **Note:** AWS recommends against using root access keys. The owner accepted that risk.

### D-073 · 2026-12-03 · P12 protocol frozen v1 before the first Bedrock call — ACCEPTED (P12-B01)
- **Hash:** `docs/p12_protocol.md` sha256 `64c72676644ea04cf0fc9b627cf64fec6297b90c9570518e2a08395241afb462`.
- **Scope widened per D-072:** B05 runs all five Bedrock verifiers; all three strong models answer directly (×3); local Mistral-7B runs on the identical pairs. H12-1 is Holm over 5.
- **Unchanged:** the job manifests (`plan.json` hashes). The stage table and cost columns of `plan.json` describe the earlier, budget-limited plan; the actual costs are in `docs/p12_cost_analysis.md`.

### D-075 · 2026-12-03 · P12 metric clarifications, recorded before the dev freeze was computed — ACCEPTED (P12-B03)
- **Freeze and H12-1 metric:** protocol §4 and §6 say "one-correct accuracy" without saying how unresolved verdicts count. P12 uses the **P11 freeze metric verbatim**: `selection_accuracy_one_correct(unresolved->first)` from `p11_analysis.sv_qual`, on the sep pairs. The strict variant (unresolved = wrong) is reported alongside as secondary.
- **Eval verifier logs for both variants:** the local Mistral-7B matched-pair run logged SV1 and SV3 on dev **and** eval in one job file, as P11 did. The eval variant is still chosen from dev only, by `scripts/p12_analysis.py --stage freeze`, before any eval metric is computed.
- **B05 variant:** each Bedrock verifier runs the injection jobs under its frozen variant only. Local Mistral-7B is not run on injected pairs; its approval covers clean matched pairs only.
- **Timing:** written before `frozen_p12.json` existed. No dev or eval accuracy of any P12 verifier had been computed.

### D-076 · 2026-12-03 · Verifier replies with no final answer at the frozen maxTokens are failures, not retried — ACCEPTED (P12-B04)
- **Observation:** one gpt-oss-120b eval call (`gsm8k_test_000611`, order BA) spent its full 2,048-token cap on reasoning and returned no final-text block. The adapter classified it `empty_output`, ledgered it and charged it.
- **Rule (same for all models and stages):**
  - such a job is a **verifier failure**;
  - it is not retried (a retry would be an extra, unplanned sample) and the frozen cap is not raised;
  - in AMTV replay it is `unresolved` (the P11 `LogSV` behaviour for a missing decision), so the controller asks for the third sample;
  - in H12-1 it counts as unresolved → first, so failures count against the verifier and are not dropped.
- **Reporting:** per-model failure counts are reported (`p12_audit.json`, cost and qualification reports).

### D-077 · 2026-12-03 · Strong-model generation: prompt-only JSON artifacts; lenient-parse sensitivity — ACCEPTED (P12-B04)
- **Observation (debug run, partial data):** Mistral Large 3 returned `invalid_output` on 226 of 900 generation runs. In every case inspected, the reply is a complete JSON object whose `reasoning` string contains raw newline characters, which strict JSON forbids. P11's local pools never hit this, because vLLM enforced the schema server-side (`server_json_schema`); Converse has no equivalent (protocol §7, "prompt-only JSON").
  - gpt-oss-120b: 18 invalid outputs of other kinds.
  - DeepSeek V3.2: 3 invalid outputs, 2 of them at the token cap.
- **Primary analysis (unchanged):** the as-run outcome, where an invalid output is a failure, exactly as in P7–P11. H12-4 uses the frozen primary strong model (gpt-oss-120b).
- **Sensitivity analysis (added, labelled `_lenient`):**
  - only for runs that ended `invalid_output`, the last reply is re-parsed with `json.loads(strict=False)`. This tolerates control characters only and invents nothing.
  - the `answer` string is scored by the official `evaluators.registry.evaluate`.
  - it is reported alongside, never in place of, the primary analysis, and it is excluded from the dominance rule.
- **Debug-run disclosure (as D-069):** the eval stage was run on partial B05 and generation data, writing to scratch only, to debug the code. This happened after `frozen_p12.json` was written. Primaries, frozen variants, the primary strong model and the tests were not changed.

### D-078 · 2026-12-03 · Two presentation fixes in the P12 analysis after the first final run — ACCEPTED (P12-B06)
- **Pareto frontiers:** the evaluation-only oracle (cost 0, highest accuracy) and the `_lenient` sensitivity rows were removed from the frontier computation. The first run listed only the oracle, which is not deployable.
- **Latency column:** `mean_lat_ms` is defined as Bedrock latency per task. The `single` and `executor_alone` rows had carried *local* vLLM latency. They now carry 0, as every other local-only policy does. Local latency is not mixed with Bedrock latency.
- **Unchanged:** accuracies, every primary test, the Holm results and the decision flags. Both runs had identical `primary`, `primary_holm` and `decision` blocks.
- **Addendum (same block, before the reports were finalized):**
  - AMTV Bedrock latency now comes from the ledger's per-attempt `wall_ms`, measured inside the client after the concurrency slot is acquired. The runner's per-job timer included queueing.
  - Mean $ per task is kept to 6 decimals; it was 4.
  - Primaries, Holm results, decisions, H12-1 and injection are byte-identical across the runs.

### D-074 · 2026-12-03 · Bedrock generation backend for strong-model baselines — ACCEPTED (P12-B04; recorded late, at G12)
- **What:** `ModelConfig.backend` gains `bedrock_converse`. Its settings (region, prices, price status, concurrency, retries, `send_top_p`) live in the existing `serving` map, so no new hashed field is added and every earlier config hash is unchanged.
- **Configs:** `configs/models/bedrock-*.yaml` and `configs/experiments/p12_*_gen.yaml`, using the frozen `v1` single-agent prompt, `strict_json`, temperature 0.7, top-p 0.8, and the p11_eval subset × 3 repetitions. Converse has no seed.
- **Ledgers:** one per model (`ledger_gen_<model>.jsonl`), so three concurrent processes never append to one file.
- **Late record:** the configs and code cited D-074 from about 9:50 PM ET, but this entry was written only during G12 finalization. The content matches what was run.

### D-079 · 2026-12-03 · Frozen runner restored; Bedrock client injected through `client_factory` — ACCEPTED (P12-B07)
- **Finding (G12 audit):** `data/manifests/main_study_v1.sha256` (P6 freeze) checksums `src/multiagentfailbench/experiments/runner.py`. P12 had added a 4-line `bedrock_converse` branch to `build_client`, so the P6 check read 36/37.
- **Fix:** `runner.py` is restored byte-for-byte (P6 back to 37/37). The Bedrock client is now injected through the runner's existing `client_factory` argument by `scripts/p12_gen_run.py`, using the same `build_bedrock_client` function the generation runs used.
- **Effect on results:** none. The generation namespaces, traces and ledgers are unchanged. A resume through the wrapper found 900/900 runs complete and made 0 calls. The removed branch only dispatched to the same constructor.
- **Lesson:** before editing `src/`, check the frozen-package checksum list.
