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
