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
