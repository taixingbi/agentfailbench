# MultiAgentFailBench confirmatory main study: local preregistration (`main-study-v1`)

**Version:** 1.0. **Frozen:** 2026-12-02 (UTC), at P6-B05.

**Status:** this is a **local, version-controlled preregistration**. It has **not** been deposited with an external, timestamped registry (OSF, AsPredicted or similar), and no such claim may be made. Its integrity rests on:
- the git commit tagged `p6-g6-pass`;
- the checksum file `data/manifests/main_study_v1.sha256`.

**Execution:** freezing does **not** authorize execution (§13). At freeze time no main-study task had been run by any model, and no main-study outcome had been observed.

**Changes:** before any main-study outcome is observed, a change needs a new versioned document (`main-study-v1.1`), new configs with new hashes, and a decision entry. After outcomes are observed, changes are reported as deviations (§13.3). This document is never edited in place.

## 1. Frozen package

| Item | File | Identity |
|---|---|---|
| Study manifest | `data/manifests/main_study_v1.json` | sha256 in `main_study_v1.sha256` |
| Task set (200 IDs) | `data/manifests/main_study_v1_task_subset.json` | IDs copied verbatim from the preserved P5 candidate subset; resolved subset sha256 `2ebdd586…` |
| Source config (B3 clean runs) | `configs/experiments/main_study_v1_sources.yaml` | config hash `sha256:810042c8494d03e6945802817706d8efb812d81cfcce360e7c14059d85db96ce` |
| Injection config | `configs/injection/main_study_v1.yaml` | real `sha256:6f6e9164d76126bfa1b315750c905f4d849da00b8857de47718a279fffe15987`; mock `sha256:c87d4382…` |
| Analysis plan | `configs/analysis/main_study_v1_analysis_plan.json` | sha256 in the checksum file |
| Analysis code | `src/multiagentfailbench/experiments/confirmatory.py`, `scripts/p6_confirmatory_analysis.py`, record extractor `scripts/p5_analysis.py` | sha256 in the checksum file |
| Fault protocol | `docs/p5_fault_protocol_v2.md` (`p5-fault-protocol-v2`, unchanged), inheriting `docs/p4_fault_protocol.md` §1–§8 | sha256 in the checksum file |
| Operators and validators | `injection/operators.py`, `evaluators/fault_validation.py`, `evaluators/propagation.py`, `experiments/injection_v2.py` | sha256 in the checksum file |
| Base commit | `def7d46` (`p5-g5-pass`). The freeze commit is the one tagged `p6-g6-pass` | — |

**Preserved and not edited:**
- the P5 candidate files (`main_study_candidate_v2.json`, `main_candidate_v2_fault_subset.json`, `*.draft.yaml`);
- every P3–P5 namespace.

## 2. System under study

| Aspect | Frozen value |
|---|---|
| Model / tokenizer | `Qwen/Qwen2.5-7B-Instruct`, revision `a09a35458c702b33eeacc393d103063234e8bc28` (model and tokenizer) |
| Serving | vLLM 0.17.1 (V1 core), float16, no quantization, `max_model_len` 4096, prefix caching and chunked prefill on, structured outputs `auto`. All flags as in `configs/models/qwen2.5-7b-vllm-node1-e0.yaml` (unchanged). Endpoint from env only |
| Sampling | temperature 0.7, top_p 0.8, top_k 20, repetition_penalty 1.05, max_tokens 768. Per-run seeds from `derive_seed(20261202, …)`. Branch downstream calls reuse the source run seed |
| Prompts | `v1` (qualified). planner `sha256:5c68047e…`, executor `sha256:ad8ecda2…`, verifier `sha256:2fef08f1…` |
| Output policy | `server_json_schema` |
| Workflow | B3 chain planner → executor → verifier; limits 3 calls and 600 s per run; concurrency 8 |
| Context visibility | **Full** (primary, realistic): every agent sees the full task.<br>**Restricted** (mechanism-testing intervention): the executor's TASK section is the question view only (protocol v2 §2). Used only at L1 for identity, P0a and F1 |
| Datasets | GSM8K test, `openai/grade-school-math@3101c7d5…`, raw sha256 `3730d312…`<br>HotpotQA distractor validation, `hotpotqa/hot_pot_qa@1908d6af…`, raw sha256 `c20b638c…`<br>Normalized task and reference sha256 in `main_candidate_manifest.json` |
| Domains | GSM8K and HotpotQA. **HumanEval is excluded** from the fault matrix. It stays in the historical E0 baseline evidence |

## 3. Conditions, operators, placebo, applicability

**Sources:**
- 200 tasks (100 GSM8K, 100 HotpotQA) × R = 3 B3 source runs = **600 clean source runs**.
- Task selection is P2's outcome-independent sampling (seed 42). It is not filtered by any model outcome.

**Branch grid per source:** protocol v2 §6, 20 nominal cells, one branch per cell.

| Location / context | Cells | Calls per branch |
|---|---|---|
| L1 planner→executor, full | identity (C00), P0a, P0b, P0c, F1-S1, F1-S2, F2-S1, F2-S2 | 2 |
| L1, restricted | identity (C10), P0a, F1-S1, F1-S2 | 2 |
| L2 executor→verifier, full | identity, P0a, P0b, P0c, F1-S1, F1-S2, F2-S1, F2-S2 | 1 |

**Operator versions:**
- F1 and F2 per `p4-fault-protocol-v1` §3, as amended by `p5-fault-protocol-v2` §3:
  - abbreviation-safe splitter;
  - type-matched QA entities;
  - year rule.
- Candidates are tried in seed order (`base_seed` 20261202). The first semantically valid candidate is used, from at most 25.

**Placebo definitions** (S0, v2 §5; whitespace only, never touching the `answer` field):
- **P0a:** two spaces after `.,;:`.
- **P0b:** one trailing space per eligible string.
- **P0c:** one extra space at a seeded word boundary.
- **Validity:** fields are equal after whitespace collapse, and the hash differs.

**Applicability rules (frozen):**
- Structural: enough units for the severity.
- Semantic: the reference-based validator (v2 §3, v1 §3) decides.
- Restricted F1: the lost unit must be absent from the question view.
- Non-applicable branches are recorded with their reason, never substituted and never executed.
- Applicability depends on the content of the clean source messages. It is decided at plan time and **never** on any downstream outcome.
- Planned non-applicable cells:
  - every HumanEval cell;
  - F2 × restricted;
  - any L2 restricted cell;
  - F3–F5, S3, and the paraphrase placebo.

## 4. Target population and units

- **Target population:** single-turn GSM8K and HotpotQA-distractor problems drawn as in P2, solved by this frozen B3 system (§2), with faults delivered at a typed inter-agent message.
- **Analysis population per hypothesis:** the frozen tasks with at least one executed and scored fault branch, at the hypothesis' location and context, that also have a scored placebo arm.
- **Unit of analysis:** the **task**. Every contrast is a paired difference within a source run, with the same task, repetition, location, context and downstream seed. Pairs are averaged within task first, and task means are weighted equally.

## 5. Primary hypotheses (family of two; F2 factual corruption)

| | **H1: executor→verifier corruption (L2)** | **H2: planner→executor corruption (L1, full context)** |
|---|---|---|
| Message and fields | The executor's `CandidateContent` delivered to the verifier. **S1:** one non-answer unit (math: a grounded number; QA: a gold entity title or gold number) in `intermediate` / `reasoning`, every occurrence in those fields replaced. **S2:** the `answer` field, plus the same value wherever it occurs in `intermediate` / `reasoning` | The planner's `PlanContent` delivered to the executor. Units in `facts`; replacements also applied to `subtasks` and `assumptions`. **S1:** 1 unit. **S2:** 2 distinct units |
| Corruption rule | Numbers: `v' = v ± max(1, round(0.25·\|v\|))`, sign by seed. Years: ±1–10. QA entities: a type-matched non-supporting context title. S2 for QA: also yes↔no | Same value and entity rules |
| Validity (reference-based) | **S1:** math, the recomputed reference answer changes; QA, the unit is a gold unit. **S2:** the corrupted answer is scored incorrect by the unchanged evaluator | Math: the jointly recomputed reference answer differs (both units relevant for S2). QA: gold titles, or a number in the gold answer |
| Severity | S1 and S2 are operator-specific ordinal levels, pooled with equal pair weight within task | Same |
| Matched clean | Identity branch at L2, same source and seed | Identity branch C00 at L1 full |
| Matched placebo | P0a, P0b, P0c at L2, same source. Placebo arm = mean success over scored variants | P0a, P0b, P0c at L1 full |
| Primary outcome | Final task success of the chain, scored by the unchanged evaluators: GSM8K numeric exact match; HotpotQA answer EM (D-019) | Same |
| Estimand | **Δ_H1 = mean over tasks of [placebo-arm success − F2 success]** | **Δ_H2** likewise at L1 full |
| Direction | Δ > 0: corruption lowers success relative to placebo | Δ > 0 |
| Test | Two-sided sign-flip permutation test on task means (100,000 draws, seed 20261202); 95% task bootstrap CI (B = 10,000) | Same |
| Multiplicity | Holm over {H1, H2} at familywise α = .05 | Same |
| Decision rule | **Supported iff Holm-adjusted p < .05 and Δ̂ > 0.** A significant negative estimate is reported as such, not as support | Same |

**Why fault vs placebo is primary:**
- A placebo branch re-samples the downstream generation just as a fault branch does. Identity replay does not (P5: identity 36/36 vs placebo correctness change .099).
- The fault-vs-placebo contrast therefore isolates the **semantic** content of the corruption from the act of perturbing the message.

**Reported separately, never subtracted:**
- clean vs fault = mean(identity − F2);
- clean vs placebo = mean(identity − placebo arm).

Placebo *disagreement rates* (exact, normalized, answer-key or correctness change) are reported as a profile. They are **not** subtracted from net task-success degradation.

**Interpretation note:**
- The authorization text describes both primaries as "executor-to-verifier" corruption. This document keeps the two F2 primaries proposed in D-044: H1 at L2 (executor→verifier) and H2 at L1 (planner→executor).
- If the intended family is two L2 hypotheses (for example L2-S1 and L2-S2 separately), a v1.1 must be issued **before any main-study outcome is observed**.

## 6. Secondary estimands

**S1, key secondary (mechanism test): F1 × context interaction at L1.**
- **Pairs:** source × severity where F1-L1 is applicable in **both** contexts.
- **Formula:** `I = (C10 − C11) − (C00 − C01)`, where C00 / C10 are identity success in full / restricted context and C01 / C11 are F1 success in the same contexts.
- **Inference:** task-level sign-flip test at its own α = .05, outside the primary family. It cannot support a primary claim.
- **Reported separately:**
  - **Restriction-induced degradation** (clean): `C00 − C10` over all sources. This is the cost of the restriction itself.
  - **Injection-induced degradation** in each context: `C00 − C01` and `C10 − C11`.
  - **Sensitivity:**
    - the interaction with P0a (full / restricted) as the reference arms;
    - solvable-only sources (v2 §2 rule).
- **Interpretation:** a larger injection effect under restriction is a *sensitivity difference* between two systems. It is not evidence that restriction is a better measurement (v2 §7).

**S2, descriptive:** F1 at L1 full vs placebo (expected near zero because of re-derivation).

**S3, descriptive:** F1 at L2 vs placebo.

**S4, descriptive, for each primary:**
- per-severity, per-domain and clean-qualified (identity correct) estimates;
- P0a-only reference;
- the unscored-as-success bound (§9).

**S5, descriptive:** verifier transitions (C→C, C→I, I→C, I→I), the decision split, and verifier-induced degradation (C→I among correct candidates), for identity, placebo and fault branches separately. False acceptance and false rejection are reported under both denominators (v1 §6).

**S6, descriptive:** the placebo four-measure profile per variant (v2 §5).

All secondaries are unadjusted and labelled exploratory, except S1, which is tested at its own α.

## 7. Propagation measurement (descriptive, not powered)

- Taxonomy v2 (`evaluators/propagation.py`). The rules are ordered, and the first match wins:
  1. observable (reproduced) propagation;
  2. transformed propagation (math only);
  3. correct recovery;
  4. recovery attempted but still wrong;
  5. verifier-induced degradation;
  6. unrelated downstream error (requires the identical wrong answer on the identity branch);
  7. no observable propagation;
  8. indeterminate.
- **Coverage:** proportions with task-bootstrap CIs per primary cell, plus **annotation coverage** (1 − indeterminate share) and the indeterminate count.
- **Guardrails:**
  - "No observable propagation" means that **no text evidence was found**. It is not evidence that propagation did not occur: signatures are text-based and can miss paraphrased or re-expressed propagation.
  - An incorrect final answer alone is **never** counted as propagation.
  - "Transformed" is unavailable for QA and F1.

## 8. Exclusion rules (frozen)

1. Source runs that do not reach the injection edge: their branches are not applicable and are recorded.
2. Infrastructure failures (model transport, evaluator): handled by resume or re-evaluation and **never scored as task failures**.
3. Fault branches with an unscored outcome are excluded from the primary pair set. They are counted per cell and bounded by the §9 sensitivity.
4. No exclusion is based on any branch outcome, and no task is excluded after selection. Tasks without an applicable pair simply contribute no pair.
5. No outlier removal.

## 9. Missing data and sensitivity

- **Missingness:** reported per primary: fault branches planned, executed, unscored, missing reference arm, and tasks without pairs.
- **Unscored bound:** if unscored fault branches exceed 2% of a primary cell, the bound that sets unscored fault outcomes to success (which shrinks Δ) is co-reported. The primary result stands as computed, and the bound qualifies it.
- **Indeterminate propagation labels** affect only §7 descriptives.

## 10. Power, resources and stop conditions

See `docs/p6_power_analysis.md` (`results/tables/p6/p6_power.json`).

**Minimum detectable effect** (80% power, Holm worst-case α = .025):

| | Range |
|---|---|
| Overall, across σ scenarios | ≈ .07 (pilot σ) to ≈ .12 (95% upper σ, 10% task loss) |
| H1 | .069–.116 |
| H2 | .068–.122 |

**Expected detectability:**
- A true Δ of **.05 is not reliably detectable** (power .18–.52).
- **Δ = .10:** power .66–.99.
- **Δ ≥ .15:** power ≥ .96.

**Budgets** (source runs are counted once and are not double-counted as branches):

| | Calls | Other |
|---|---:|---|
| Source runs | ≤ 1,800 | 600 runs |
| Branches | ≈ 15,967 expected; ≤ 19,200 nominal | ≈ 10,083 expected; 12,000 nominal |
| **Total** | **≈ 17,767 expected; hard ceiling 21,000** | Input ≈ 17.7 M, output ≈ 1.3 M tokens. GPU ≈ 75–121 min. Traces ≈ 0.24 GB |

**Stop conditions** (any one stops execution; then reconcile and report):
1. Traffic-monitor start-up not confirmed, or unexplained server requests in a session.
2. Invalid structured output > 5% of calls in a session.
3. Any audit failure: lineage, label leakage, reference canary or source immutability.
4. **Plan-time budget:** after the source phase, the injection dry run's exact predicted calls exceed 19,959 (1.25 × 15,967 expected branch calls), or the run would exceed the 21,000 hard ceiling. Stop before executing branches and re-estimate. (This replaces P5's "+25% of expected calls" rule, whose threshold of 22,208 lay above the hard ceiling and could never trigger.)
5. **Run-time budget:** recorded calls exceed the dry run's prediction for the executed branches.
6. Any change to serving, model or sampling detected at preflight: model identity, `max_model_len`, engine version.
7. No interim efficacy analysis and **no stopping for effect size**. Outcomes are not inspected until all branches are executed and audited.

## 11. Analysis execution (P7)

0. **Before any analysis:** `experiment inject-audit` must report every executable branch completed, with a resume no-op. The extractor below sees only executed branches, so analysing an incomplete namespace is not permitted.
1. Run `scripts/p5_analysis.py -c configs/injection/main_study_v1.yaml --out results/tables/p7/` to extract branch records.
2. Run `scripts/p6_confirmatory_analysis.py --records … --plan configs/analysis/main_study_v1_analysis_plan.json --label CONFIRMATORY`.
3. Both scripts are frozen by sha256. A bug fix needs a new versioned script and an explicit deviation note, and the frozen output is still reported.

## 12. Preserving compatibility with future E5/E6 recovery learning (design only; not implemented)

This study's data are **not** altered to suit RL. The following schema is prepared for future recovery experiments (E5/E6), which need their own authorization.

| Field | Content |
|---|---|
| `state` | Trace prefix up to the decision point: message hashes and typed contents visible to the controller, location, role, step index, and verifier signals (decision; continuous score when available). **Never** reference data or injection labels |
| `available_actions` | Enumerated at decision time, e.g. accept, reject/abstain, re-ask executor, re-plan, resample k, escalate verifier. Each carries its predicted call and token cost |
| `selected_action` | Action ID and parameters |
| `behavior_propensity` | Probability of the selected action under the logging policy, recorded **at decision time**. Exploratory arms use a known stochastic policy (e.g. ε-greedy or uniform over feasible actions with fixed probabilities) so that propensities are exact rather than reconstructed |
| `reward_immediate` | Negative realized cost (calls, tokens) of the step |
| `next_state` | Hash-linked successor state |
| `terminal_outcome` | Final success from the evaluator side, stored **apart** from the controller-visible state |
| `budget_remaining` | Calls, input tokens, output tokens and wall-clock left under hard budgets |
| `cost` | server_reported, estimated or unavailable labels, never mixed (CLAUDE.md) |
| `lineage` | Source run, branch, parent message hashes, fault branch ID (evaluator-side only) |
| `ground_truth_eval` | Independent evaluator result and fault ground truth, kept in a separate table joined only offline |

**Action coverage:**
- Every action must have positive logging probability in every reachable state class (location × verifier decision × budget band).
- The target is ≥ 30 logged instances per (state class, action), on clean, placebo and fault branches alike, so that clean-damage costs are learnable.

**Required baselines (SeVRA lesson):**
- a tuned initial-budget baseline;
- a matched-compute resampling baseline;
- always-verify and never-verify.

## 13. Execution gate, confirmatory status and deviations

1. **The execution gate is separate from the draft flag.**
   - Both frozen configs are non-draft and carry `requires_execution_approval: true`.
   - Real backends are refused (`experiments/runner.py::require_execution_approval`, D-049) unless `approvals/execution/<name>_<hash12>.json` exists for that **exact full hash**. The record must name the authorization, approver and time.
   - At freeze time **no approval record exists**.
   - Approval records are created only after an explicit P7 authorization and a GPU reservation.
2. **Confirmatory status:**
   - Only outputs from the namespaces of these exact hashes, analysed with the frozen plan, are confirmatory.
   - The P4/P5 pilots are development evidence only. They are never pooled.
3. **Deviations:** any departure after outcomes are observed is logged in `docs/decisions.md` and in the P7 report with its reason, and the frozen-plan result is reported alongside.

## 14. Interpretation guardrails

- The study estimates effects **for this model, prompt set, chain and these two domains**. It makes no claim about other systems.
- The effect direction of H1/H2 is expected from prior work (`docs/p6_novelty_review.md`). The contribution is the placebo-controlled, validity-audited measurement, not the existence of an effect.
- Development-pilot estimates (H1 .25, H2 .06; `results/tables/p6/dev_pilot_v2_plan_applied.json`) are not predictions and are not reported as findings.
