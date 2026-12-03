# P11 protocol (`p11-protocol-v1`): adaptive multi-tier verification and system-level failure injection

**Frozen:** 2026-12-02, about 6:25 PM ET (P11-B01), before any P11 model call.
- **Threshold values:** fixed on `p11_dev` by the rules in §7, frozen in `results/tables/p11/frozen_thresholds.json` (B06), before any `p11_eval` analysis.
- **Changes:** need a `p11-protocol-v1.1` and a decision entry.

**Scope:**
- P0–P10 are unchanged. P11 is a **new, separate study**, not part of the P7 confirmatory experiment.
- Previously observed findings (P7–P10) motivate P11 hypotheses but are not P11 evidence.

## 1. Research questions

| RQ | Question |
|---|---|
| RQ1 | Does multi-tier verification reduce the impact of corrupted handoffs? |
| RQ2 | Can disagreement-triggered escalation reduce harmful verification? |
| RQ3 | Does adaptive verification outperform matched-budget self-consistency? |
| RQ4 | How does verification reliability change with failure location, severity, model and budget? |
| RQ5 | Can observable runtime signals support reliable recovery decisions? |

## 2. Hypotheses (P11; tested on `p11_eval`; Holm over the three primaries)

All primaries use paired task-level differences, a two-sided sign-flip test (100,000 draws, seed 20261224) and a task bootstrap 95% CI (B = 10,000). A hypothesis is **supported** iff its Holm p < .05 and the estimate is in the stated direction.

**H11-1 (RQ3, primary):**
- Accuracy(AMTV-sep) − Accuracy(adaptive self-consistency, ASC) > 0, on Qwen.
- **Budget matching:** ASC's maximum sample count `k_max` is the smallest value in {3, 4, 5} whose mean calls on `p11_dev` are ≥ AMTV-sep's mean calls on `p11_dev`. This matching favours ASC.
- Matched-token and fixed-SC comparisons are reported as secondary.

**H11-2 (RQ2, primary):**
- Damage(B4) − Damage(AMTV-sep) > 0, where damage = P(final wrong | executor candidate A correct).
- Evaluated on tasks whose A is correct; task-level.

**H11-3 (RQ1, primary):**
- Placebo-controlled F2 degradation is **smaller** under AMTV-sep than under B4.
- Per task: D_arch = mean over the task's F2 branches (L1 and L2, S1 and S2) of [placebo-arm success − F2 success].
- Test D_B4 − D_AMTV > 0.

**Secondary (unadjusted, labelled):**
- AMTV-comb vs ASC.
- AMTV vs fixed SC at k = 3 and 5.
- The full baseline table B0–B9 at matched calls and matched tokens.
- Light-verifier metrics.
- Strong-verifier qualification metrics.
- Location / severity / F1 effects.
- Mistral and heterogeneous replications.
- Budget sensitivity.
- Learned controllers.

## 3. Data and models

**Splits** (`data/manifests/p11_split.json`, `scripts/p11_build_split.py`):
- **Source:** GSM8K test and HotpotQA validation. Eligible IDs minus **every** pilot, P7 main, P8 and P10 ID; 0 overlap was verified.
- **`p11_dev`:** 100 + 100 tasks. Used for qualification, thresholds and controller training. The pilot is a 40-task subset.
- **`p11_eval`:** 150 + 150 tasks. Used for independent evaluation only, R = 1.

**Models** (unchanged serving; see §9):
- **Qwen2.5-7B-Instruct:** gpu-node-1, vLLM 0.17.1.
- **Mistral-7B-Instruct-v0.3:** gpu-node-2, vLLM 0.34.0. The version difference is a recorded confound.

**Prompts and sampling:**
- Candidate generation uses the frozen v1 prompts and E0 sampling (T 0.7, top-p 0.8, top-k 20, repetition penalty 1.05, 768 tokens).
- **B5** uses `v1-p10v-s2`; **B1** uses `v1-p8x`.

## 4. Candidate pools (logged once; all policies are evaluated on the identical pools)

Pools per model, for every P11 task:

| Pool | Config | Contents |
|---|---|---|
| Single-agent samples | `p11_{qwen,mistral}_single` | S1…S5 = reps 0–4, independent seeds; the task only |
| Original 3-role chain | `p11_{qwen,mistral}_chain` | A = executor candidate (2 calls); B4 = verifier final (3 calls) |
| Strengthened verifier on the identical A | `configs/p11/b5_*` (L2 replay, verifier prompt `v1-p10v-s2`) | B5 final |
| Strong single | `p11_qwen_strong_single` | B1 (Qwen only) |

**Rules:**
- **Independence:** S1…S5 never see A, and A never sees S. They are independent *runs*, not necessarily statistically independent errors.
- **Answer equivalence:** the evaluator-free answer key (`evaluators/answer_keys`).
  - GSM8K: deterministic numeric normalization (exact fraction).
  - HotpotQA: SQuAD normalization.
  - A QA key mismatch where one normalized answer contains the other is logged as `possible_paraphrase`. It is reported, not merged.

## 5. Strong verifier (non-rewriting; selects A, B or abstains)

**Inputs:** the task (with its context), candidate A and candidate B (answer, reasoning, intermediate results).
- Candidates are labelled "Candidate 1/2", never by source.
- Each pair is run in **both orders**, which counterbalances position.

| Variant | Mechanism | Calls per pair |
|---|---|---|
| SV1 discrete pairwise | JSON `{evidence, selection ∈ {1, 2, abstain}}`, schema-enforced, T = 0 | 2 (both orders) |
| SV2 continuous pairwise | LLM-as-a-Verifier style: per candidate, a single digit 1–9 correctness score in a pairwise prompt. Expected score = Σ_d p(d)·d over the first-token logprobs of digits (top-20), renormalized over digit mass. Δ = E[s_A] − E[s_B], averaged over both orders. Valid-digit probability mass is recorded per call (meaningfulness check) | 4 (2 candidates × 2 orders) |
| SV3 multi-criteria | JSON with 4 criteria (task requirements, reasoning consistency, evidence/fact consistency, answer validity), each 1–5 per candidate (prompted, not logprob). Aggregate = sum. Select the higher; tie → abstain. T = 0 | 2 (both orders) |

**Order aggregation:**
- **SV1:** the selection must agree across orders, otherwise "unresolved".
- **SV2:** mean Δ over the two orders.
- **SV3:** the sum over orders.

**Qualification on `p11_dev` disagreement pairs:**
- accuracy on one-correct disagreements;
- pairwise ranking accuracy;
- calibration (SV2);
- position bias (P(first chosen) − .5);
- harmful selection (picks the wrong one of a one-correct pair);
- cost.

The **frozen strong verifier** is the variant with the highest dev one-correct selection accuracy. Ties go to the fewest calls. If no variant beats the light rule (always A on disagreement) on dev with a CI excluding 0, it is reported as **not qualified**. AMTV still runs with the best variant, labelled experimental.

## 6. Controller (deterministic; no ground truth, labels, severities or outcomes as inputs)

**AMTV-sep:** A = chain executor candidate (2 calls), B = S1 (1 call).
1. If key(A) = key(B), return A. Cost: 3 calls.
2. Otherwise, if the budget allows, call the frozen SV on (A, B). If it resolves (SV2 |Δ| ≥ τ; SV1/SV3 consistent non-abstain), return the selected **existing** candidate.
3. Otherwise, if the budget allows, request S2 as a third candidate and take the majority over {A, B, S2} by key.
   - **Tie handling:** if all three differ, return the SV-preferred candidate if any, else A (preserved).
4. If the budget is exhausted at any step, return A (REVERT/KEEP_EXECUTOR).
5. **ABSTAIN variant:** abstain when all candidates disagree and SV is unresolved. It is reported with coverage, and abstentions count as failures in the accuracy denominator.

**AMTV-comb:** the same algorithm with A = S1, B = S2, third = S3 (combined planner/executor = single agent).

**Budgets:** extra calls beyond the base candidate cost ∈ {0, 1, 2, 3, 4}. The controller stops when the next action exceeds the budget. Average and maximum calls are reported.

**Rules:**
- The verifier never rewrites. The controller selects only existing independently generated candidates.
- Candidate A is preserved in the trace and records.

## 7. Frozen threshold rules (values fit on `p11_dev` in B06)

- **τ for SV2:** the smallest |Δ| in {0, .25, .5, 1, 1.5, 2} that maximizes AMTV-sep dev accuracy. Ties go to the larger τ.
- **ASC `k_max`:** as in H11-1.
- **ASC stopping rule:** sample sequentially, and stop when one answer key has 2 votes, or at `k_max`. The final answer is the plurality; ties go to the earliest sample.
- **Fixed SC:** majority over the first k samples; ties go to the earliest.

## 8. System-level failure injection (Qwen primary; Mistral replication if the budget allows)

**Engine:** protocol-v2 operators (unchanged, deterministic, reference-validated) over the frozen `p11_*_chain` sources, `p11_eval` only (plus the 40-task dev pilot).

| Location | Meaning | Cells | Notes |
|---|---|---|---|
| L1 planner→executor | Plan corrupted. A' = executor output | identity, P0a, F1-S1, F2-S1, F2-S2 | Compatible with P7 |
| L2 executor→comparison/verifier, **all copies** | The candidate itself is corrupted (A' delivered everywhere) | identity, P0a, F2-S1 (reasoning value), F2-S2 (answer) | Compatible with P7 |
| L3 candidate→strong verifier, **one copy** | Only the SV's copy of A is mutated (F2-S1/S2, P0a from the L2 manifest). The preserved A is unchanged and returned if selected | P0a, F2-S1, F2-S2 | Applicable only on states that escalate; SV calls only |
| L4 verification decision→controller | Control-plane fault | — | **Offline simulation only** (flip the SV selection), labelled as control-plane, never as a semantic model failure |
| L5 recovery output→final selection | — | — | **Not applicable**: no downstream model consumes it, so the effect is deterministic |

**Under faults:**
- **B4:** the branch's verifier final.
- **AMTV-sep:** A' vs clean S1 (+ frozen SV on A' as delivered, in one order randomized by a branch-ID hash; + S2).
- **B6:** A' vs S1, then the S2 majority.

**Metrics:**
- propagation (taxonomy v2 for B4; signature in the AMTV final);
- detection (escalation on faulted A');
- recovery;
- harmful recovery;
- success;
- placebo-controlled degradation;
- escalation frequency;
- unresolved disagreement;
- budget exhaustion.

Natural (clean) errors are reported separately from injected ones.

## 9. Budgets, serving and stops

- **Calls:** ≤ 40,000 total (pilot ≤ 4,000). Per-block plans are recomputed from measured throughput.
- **Serving:** unchanged on both nodes. A preflight runs per session; each session has a traffic monitor (Δ counter = own calls).
- **Stop conditions:** as in the authorization §18.
- **Scope reduction**, in outcome-independent order: Mistral fault replication → SV3 on Mistral → dev size for Mistral SV qualification.

## 10. Gate G11 (integrity, not results)

| # | Criterion |
|---|---|
| G11.1 | Protocol frozen before P11 calls; thresholds frozen on dev before eval analysis |
| G11.2 | All namespaces complete or reduced by a documented rule; audits ok; traffic clean on both nodes; ceilings respected |
| G11.3 | No ground truth, labels or eval outcomes in controller inputs, verified by code inspection and a feature check; no candidate-A leakage to resamplers |
| G11.4 | Mandatory comparisons done: ASC vs AMTV; B0–B9 at matched calls and tokens |
| G11.5 | Analyses and figures reproducible; paper claims machine-checked |
| G11.6 | P0–P10 artefacts unchanged (checksums, digests, tags) |
| G11.7 | Regression tests and lint pass; deliverables present |
