# P12 cost estimate (B01)

Written for the project owner, to approve a cloud spending ceiling. Generated from `results/tables/p12/plan.json` (`scripts/p12_plan.py`), which counts every planned call from the real frozen P11 payloads.

## 1. Prices used (USD per 1M tokens, us-east-1, on-demand Standard)

Source: https://aws.amazon.com/bedrock/pricing/, read 2026-12-03 (UTC). The page shows no last-updated date.

| Model | Input | Output | Status |
|---|---:|---:|---|
| DeepSeek v3.2 | 0.62 | 1.85 | verified on page |
| Mistral Large 3 | 0.50 | 1.50 | verified on page |
| Gemma 3 27B | 0.23 | 0.38 | verified on page |
| Qwen3 32B | 0.40 | 1.56 | **upper bound, unverified**: no us-east-1 Standard row found. 2× the highest row seen ($0.20/$0.78, model-customization inference, US East) |
| gpt-oss-120b | 0.309 | 1.236 | **upper bound, unverified**: no us-east-1 Standard row found. 2× the Sydney Standard row ($0.1545/$0.618) |

**Reasoning tokens:** Converse reports reasoning output inside `outputTokens`, which is billed at the output rate. The page does not state this verbatim; the estimate therefore assumes the worst case (§2). Ledger costs for the two unverified models carry the label `upper_bound_unverified` and are never mixed with page-verified costs.

## 2. Workload and cost bounds

**Worst case:** every call hits its `maxTokens` cap (verify: 512, or 2,048 for models that may reason; generate: 1,024, or 3,072 for models that may reason), and input = characters / 2.5 + 64 tokens. Roles whose model is chosen at B03 (`<primary_strong>`, `<primary_medium>`) are priced as the most expensive model of the tier.

**Expected:** characters / 3.5 input tokens, with 180 output tokens per verification call and 350 per generation call, plus 900 for models that may reason.

| Stage | Model | Calls | Worst $ | Expected $ |
|---|---|---:|---:|---:|
| Smoke (4 calls per model) | all 5 | 20 | 0.04 | 0.03 |
| B03 dev qualification: 62 pairs × SV1, SV3 × 2 orders | Qwen3-32B | 248 | 1.02 | 0.57 |
| | gpt-oss-120b | 248 | 0.80 | 0.45 |
| | Mistral Large 3 | 248 | 0.47 | 0.26 |
| | DeepSeek V3.2 | 248 | 1.29 | 0.74 |
| B04 eval: 81 pairs × frozen variant × 2 orders | Qwen3-32B | 162 | 0.65 | 0.36 |
| | gpt-oss-120b | 162 | 0.51 | 0.29 |
| | Mistral Large 3 | 162 | 0.29 | 0.16 |
| | DeepSeek V3.2 | 162 | 0.82 | 0.47 |
| B04 strong-model generation: 300 eval tasks × 3 samples (direct = sample 1; resampling = 1–3) | primary strong | 900 | 6.03 | 2.71 |
| B05 injection: 477 jobs (160 tasks) × 2 orders | primary medium | 954 | 3.71 | 2.06 |
| | primary strong | 954 | 4.64 | 2.61 |
| **Required total** | | **4,468** | **20.27** | **10.70** |
| Optional: Gemma 3 27B, B03 + B04 | Gemma 3 27B | 410 | 0.29 | 0.17 |

## 3. Proposed limits and fail-closed rules

- **Ceiling $25, 5,000 calls**, enforced by one global ledger (`results/tables/p12/ledger.jsonl`). Each attempt reserves its worst-case cost before it is sent. Retries and failed attempts are charged (at worst case when usage is unknown).
- **Headroom:** $4.73 and 532 calls over the required worst case. This covers retries.
- **Reduction rules (outcome-independent, applied in order if the ledger projects an overrun):**
  1. drop optional Gemma;
  2. cut generation samples from 3 to 2;
  3. cut B05 to the first 320 jobs in the seeded task order;
  4. drop B05 for the medium tier.
- **Concurrency:** 2 per model at start, up to 4 only after clean smoke behaviour.
- **Not counted here:** any local GPU work. None is planned (see protocol §7 on the local Mistral-7B comparison).
