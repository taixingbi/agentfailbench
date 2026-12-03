# P12-B03/B04: verifier qualification on identical frozen P11 pairs

Written for the project owner and reviewers. Times are ET; machine logs stay in UTC. Every number is rendered from result files by `scripts/p12_reports.py`.

**Evidence class:** dev freeze (write-once `frozen_p12.json`, sha256 `605535fb7b3b5502…`) and eval qualification. Every verifier judged the **same** Qwen2.5-7B P11 'sep' disagreement pairs (A = chain executor, B = independent single-agent sample S1), 62 dev and 81 eval, in both candidate orders, with the frozen P11 SV1/SV3 prompts. Only the verifier backbone differs.

## 1. Dev qualification and freeze (dev only)

Metric: `selection_accuracy_one_correct(unresolved->first)` (P11 freeze metric, D-075). Rule: the higher of SV1/SV3 per model; primary strong / medium = best of tier on dev.

| Verifier | Tier | SV1 dev | SV3 dev | Frozen | Strict (unresolved = wrong), frozen |
|---|---|---|---|---|---|
| Mistral-7B (local, vLLM) | local 7B | 0.611 [0.444, 0.778] (n=36) | 0.528 [0.361, 0.694] (n=36) | **SV1** | 0.389 [0.222, 0.556] (n=36) |
| Qwen2.5-7B (local, vLLM; P11 logs) | local 7B | (P11) | (P11) | SV3 (P11 frozen) | — |
| Gemma 3 27B | medium | 0.778 [0.639, 0.917] (n=36) | 0.694 [0.528, 0.833] (n=36) | **SV1** | 0.694 [0.528, 0.833] (n=36) |
| Qwen3-32B | medium | 0.833 [0.694, 0.944] (n=36) | 0.667 [0.500, 0.806] (n=36) | **SV1** | 0.750 [0.611, 0.889] (n=36) |
| gpt-oss-120b | strong | 0.944 [0.861, 1.000] (n=36) | 0.944 [0.861, 1.000] (n=36) | **SV1** | 0.944 [0.861, 1.000] (n=36) |
| Mistral Large 3 | strong | 0.806 [0.667, 0.917] (n=36) | 0.722 [0.556, 0.861] (n=36) | **SV1** | 0.778 [0.639, 0.917] (n=36) |
| DeepSeek V3.2 | strong | 0.861 [0.750, 0.972] (n=36) | 0.667 [0.528, 0.833] (n=36) | **SV1** | 0.806 [0.667, 0.917] (n=36) |

**Frozen:** primary strong = **gpt-oss-120b**, primary medium = **Qwen3-32B** (frozen 2026-12-03T02:54:43Z UTC, before any eval metric was computed).

## 2. Eval qualification (frozen variant; n = eval one-correct pairs)

| Verifier | Variant | One-correct acc. (unres.→first) | Strict | Harmful selection | Resolved | Order-consistent | P(first position) | Mean tokens/pair |
|---|---|---|---|---|---|---|---|---:|
| Mistral-7B (local, vLLM) | SV1 | 0.604 [0.458, 0.729] (n=48) | 0.375 [0.229, 0.521] (n=48) | 0.083 [0.021, 0.167] (n=48) | 0.494 [0.383, 0.605] (n=81) | 0.543 [0.432, 0.654] (n=81) | 0.5556 | 2909.2 |
| Qwen2.5-7B (local, vLLM; P11 logs) | SV3 | 0.625 [0.500, 0.750] (n=48) | 0.625 [0.500, 0.750] (n=48) | 0.312 [0.188, 0.438] (n=48) | 0.938 [0.876, 0.988] (n=81) | — | — | 2686.5 |
| Gemma 3 27B | SV1 | 0.792 [0.667, 0.896] (n=48) | 0.729 [0.604, 0.854] (n=48) | 0.146 [0.062, 0.250] (n=48) | 0.741 [0.642, 0.827] (n=81) | 0.765 [0.667, 0.852] (n=81) | 0.4753 | 2603.4 |
| Qwen3-32B | SV1 | 0.833 [0.708, 0.938] (n=48) | 0.771 [0.646, 0.896] (n=48) | 0.083 [0.021, 0.167] (n=48) | 0.716 [0.617, 0.815] (n=81) | 0.753 [0.654, 0.852] (n=81) | 0.5062 | 2666.2 |
| gpt-oss-120b | SV1 | 0.854 [0.750, 0.958] (n=48) | 0.833 [0.729, 0.938] (n=48) | 0.125 [0.042, 0.229] (n=48) | 0.688 [0.588, 0.787] (n=80) | 0.912 [0.838, 0.963] (n=80) | 0.3937 | 3328.1 |
| Mistral Large 3 | SV1 | 0.792 [0.667, 0.896] (n=48) | 0.667 [0.542, 0.792] (n=48) | 0.062 [0.000, 0.125] (n=48) | 0.617 [0.518, 0.728] (n=81) | 0.691 [0.593, 0.790] (n=81) | 0.4877 | 2736.5 |
| DeepSeek V3.2 | SV1 | 0.812 [0.688, 0.917] (n=48) | 0.688 [0.562, 0.812] (n=48) | 0.104 [0.021, 0.208] (n=48) | 0.593 [0.481, 0.704] (n=81) | 0.753 [0.654, 0.840] (n=81) | 0.4444 | 2581.3 |

## 3. H12-1: selection accuracy vs the local Qwen2.5-7B verifier (paired by eval pair; Holm over 5)

| Contrast | Difference | p (sign-flip) | p (Holm) |
|---|---|---:|---:|
| H12_1[DeepSeek V3.2] | 0.188 [0.021, 0.354] (n=48) | 0.04883 | 0.11292 |
| H12_1[Gemma 3 27B] | 0.167 [0.042, 0.292] (n=48) | 0.03764 | 0.11292 |
| H12_1[gpt-oss-120b] | 0.229 [0.083, 0.375] (n=48) | 0.01269 | 0.0627 |
| H12_1[Mistral Large 3] | 0.167 [0.021, 0.333] (n=48) | 0.076949 | 0.11292 |
| H12_1[Qwen3-32B] | 0.208 [0.062, 0.354] (n=48) | 0.01254 | 0.0627 |
| explore_selection[Mistral-7B] | -0.021 [-0.188, 0.146] (n=48) | 1.0 | exploratory |

**Reading:** no Bedrock verifier is significantly better than the local 7B verifier after Holm correction. This is a *capability* comparison on identical pairs. It is not a parameter-count scaling law: families, training, APIs and inference settings differ (protocol §1, §7).

## 4. Output-format behaviour (prompt-only JSON on Converse)

| Verifier | SV1 parse modes (eval, per order) |
|---|---|
| Gemma 3 27B | {'extracted': 768} |
| Qwen3-32B | {'extracted': 256, 'strict': 512} |
| gpt-oss-120b | {'strict': 756} |
| Mistral Large 3 | {'extracted': 763, 'invalid': 5} |
| DeepSeek V3.2 | {'extracted': 37, 'strict': 731} |

`extracted` = a valid JSON object inside code fences or surrounding text. The P11 parser was applied to it unchanged. `invalid` = no JSON object, so that order is `invalid` and the pair is `unresolved`. Replies with no final text block (reasoning only, at the frozen `maxTokens`) are verifier failures (D-076).

