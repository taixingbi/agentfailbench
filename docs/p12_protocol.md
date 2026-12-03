# P12 protocol: stronger-verifier scaling validation

**Status: FROZEN v1** (2026-12-02, before the first Bedrock call). The sha256 is recorded in `results/tables/p12/state.json` and in D-073. Later changes are deviations with their own D-number. The scope follows the owner's full authorization (D-072): all five Bedrock models, no monetary ceiling, and 572 local GPU calls for the matched-pair Mistral-7B baseline.

Written for the project owner and reviewers.

## 1. Question

Does the P11 negative finding persist with substantially more capable verifier backbones? The finding was that the same-size strong-verifier (SV) tier adds no accuracy over a third sample, and AMTV does not beat adaptive self-consistency (ASC). P12 is a **follow-up evaluation on the existing P11 tasks and candidate pools**, not a new sample. It makes **no causal parameter-count scaling claim**: model families, training, provider APIs and inference settings differ.

## 2. Inputs (frozen P11 artefacts, reused unchanged)

- **Candidate pools:** Qwen2.5-7B P11 pools (`results/tables/p11/jobs_sv_qwen_qwen.jsonl`, `jobs_sv_inj_qwen.jsonl`). Their hashes are in `plan.json`.
  - dev: 62 'sep' disagreement pairs;
  - eval: 81 'sep' disagreement pairs out of the 300 eval tasks;
  - injection: 477 escalation jobs from 160 eval tasks.
- **Prompts:** the frozen P11 `sv1_pairwise_p11` and `sv3_criteria_p11`, used verbatim. Both candidate orders are sent; the P11 `aggregate` combines them.
- **Controller:** the P11 `RecoveryController` with the P11 AMTV-sep definition, budget 9 and the frozen P11 baselines (B0–B9, ASC k_max 5). The only component swapped is the SV backend.
- **Mistral-7B pools:** not used as candidate pools. Mistral-7B is used only as a **local verifier** on the identical Qwen pairs (§3).

## 3. Verifiers

| Label | Backend | Variants |
|---|---|---|
| local-Qwen7B | P11 logged SV (frozen SV3) | as logged |
| local-Mistral7B | gpu-node-2 vLLM, P11 `p11_sv_run.py` unchanged, on the identical dev and eval pairs (143 pairs × SV1, SV3 × 2 orders = 572 calls) | SV1, SV3. The eval variant is frozen by the §4 rule on dev |
| Qwen3-32B, gpt-oss-120b, Mistral Large 3, DeepSeek V3.2 | Bedrock Converse | SV1, SV3 (dev); frozen variant (eval) |
| Gemma 3 27B | Bedrock Converse | as above |

- **SV2 is excluded:** Converse exposes no token log-probabilities. Prompted numbers (SV3) are **not** the LLM-as-a-Verifier probability-derived method.
- **Settings:** temperature 0. No seed (Converse has none). `maxTokens` 512, or 2,048 for models that may reason.
- **Reasoning blocks** are logged separately and never parsed as a verdict. A reply with no final text block is an error.
- **Invalid, empty or failed** replies are never decisions. An order whose JSON cannot be parsed counts as `invalid`, so the aggregate is `unresolved`. Parse mode is reported.

## 4. Dev qualification and freeze (B03, dev only)

Per Bedrock model, on the 62 dev pairs × {SV1, SV3}:
- one-correct-pair accuracy (primary qualification metric);
- overall selection accuracy, harmful-selection rate, resolved rate;
- order consistency, position bias;
- latency, tokens, $.

**Freeze rules (outcome on dev only):**
1. **Variant per model:** higher dev one-correct accuracy; ties go to SV1 (cheaper).
2. **Primary strong verifier:** the strong-tier model (gpt-oss-120b, Mistral Large 3, DeepSeek V3.2) with the highest dev one-correct accuracy under its frozen variant; ties go to the lower worst-case cost.
3. **Primary medium verifier:** the better of Qwen3-32B and Gemma 3 27B by rule 2.
4. **Generation:** all three strong models answer every eval task 3 times. H12-4 uses the primary strong model.

The freeze file `results/tables/p12/frozen_p12.json` is written once, before any eval call.

## 5. Evaluation (B04) and injection (B05)

**Policies, all on the 300 p11_eval tasks, task-level, n = 300:**
1. single agent;
2. executor alone (A);
3. fixed SC;
4. ASC;
5. AMTV with local-Qwen7B SV;
6. AMTV with the medium Bedrock SV;
7. AMTV with each strong Bedrock SV;
8. strong-model resampling without a judge, for each strong model (majority of 3 strong samples; ASC on them with k_max 3);
9. strong-model direct answer, for each strong model (sample 1);
10. oracle selection over the candidate pool (evaluation only).

**Generation baselines:** they use the frozen `single_v1` prompt and the P11 evaluators. References are loaded only in `evaluators/`.

**Injection (B05):**
- cells: L1 F2-S1/S2, L2 F2-S1 (reasoning value corrupted, answer kept), L2 F2-S2 (answer corrupted), identity L1/L2, placebo P0a L1/L2;
- verifiers: the same 477 faulted jobs for local-Qwen7B (P11 logs, frozen SV3) and **all five** Bedrock verifiers, each under its frozen variant;
- sample: tasks ordered by `sha256("p12-inj-v1|task_id")`; every priority-cell escalation job is kept until the 477-job cap. **No outcome field is read.**

## 6. Frozen primary contrasts (paired by task; 20,000 sign flips; bootstrap 95% CI, 10,000 resamples)

| ID | Contrast | n | Family |
|---|---|---:|---|
| H12-1a…e | One-correct-pair selection accuracy, each of the five Bedrock SVs minus local-Qwen7B SV, on the identical eval pairs | eval one-correct pairs | F1, Holm over 5 |
| H12-2 | End-to-end accuracy: AMTV(primary strong SV) − ASC | 300 | F2, Holm over 4 |
| H12-3 | AMTV(primary strong SV) − AMTV(local-Qwen7B SV) | 300 | F2 |
| H12-4 | AMTV(primary strong SV) − strong-model direct answer | 300 | F2 |
| H12-5 | Placebo-controlled DID (F2 vs P0a, L1+L2): AMTV(primary strong SV) − AMTV(local-Qwen7B SV) | injection tasks | F2 |

**Decision rules, fixed now:**
- **Persists:** the P11 negative finding persists if H12-2 is not significantly positive.
- **Efficient:** an "efficient improvement" is claimed only if AMTV(strong) is not dominated in accuracy **and** in $ by strong direct answering or strong resampling.

Everything else is exploratory and labelled so. That includes per-model end-to-end results, the local-Mistral7B comparison, per-cell injection effects, harmful-selection and recovery rates, and the Pareto plots.

**Costs are reported separately and never converted into each other:**
- model calls, local versus Bedrock;
- tokens, local versus each Bedrock model;
- Bedrock dollars;
- latency.

## 7. Confounds and limitations (stated in every report)

- **Comparability:**
  - provider and model-family confounds;
  - the same tasks as P11 (follow-up, not an independent sample);
  - no logprobs;
  - prompt-only JSON;
  - reasoning tokens differ by model;
  - two of five prices are unverified upper bounds;
  - runtime and pricing vary over time.
- **Local Mistral-7B verifier:** it runs on the identical Qwen pairs (approved, 572 calls). Its P11 own-pool results are context only. The two local 7B servers differ in vLLM version (P11 confound).

## 8. Limits and stop conditions

- **Limits:**
  - no monetary or call ceiling (D-072); costs are tracked and reported;
  - a runaway guard ($400 / 30,000 calls, about 10× the plan) stops only a looping bug and is not a budget;
  - local GPU: only the 572 approved verifier calls;
  - no downloads, serving changes, IAM/quota/billing changes or RL.
- **Stops:**
  - any identity other than the owner-authorized one;
  - any request containing non-agent-visible keys (asserted per job);
  - an error rate above 10% on a model after 40 calls (that model is paused and recorded as an access limitation);
  - the runaway guard (treated as a defect, investigated before resuming).
