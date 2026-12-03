# P12-B04: verifier scaling, end-to-end accuracy and generation baselines

Written for the project owner and reviewers. Times are ET; machine logs stay in UTC. Every number is rendered from result files by `scripts/p12_reports.py`.

**Evidence class:** follow-up evaluation on the P11 eval tasks (n = 300) and the frozen P11 Qwen2.5-7B pools. This is not a new independent sample. Every AMTV row replays the P11 controller (AMTV-sep, budget 9) unchanged; only the strong-verifier backend is swapped. Strong-model rows are new Bedrock generations on the same 300 tasks (3 samples each, frozen `single_v1` prompt).

## 1. Frozen primary contrasts (task-paired; 20,000 sign flips; Holm over the 4 end-to-end primaries)

| Contrast | Estimate | p | p (Holm) |
|---|---|---:|---:|
| H12_2_AMTVstrong_minus_ASC | 0.013 [-0.017, 0.043] (n=300) | 0.503225 | 0.587774 |
| H12_3_AMTVstrong_minus_AMTVlocalQwen | 0.030 [0.007, 0.057] (n=300) | 0.03613 | 0.14452 |
| H12_4_AMTVstrong_minus_strongDirect | -0.023 [-0.060, 0.013] (n=300) | 0.293887 | 0.587774 |
| H12_5_DID_localQwen_minus_strong | 0.033 [0.001, 0.064] (n=154) | 0.04989 | 0.14967 |

**Decision rules (protocol §6):** P11 negative finding persists = **True**. AMTV with gpt-oss-120b dominated (accuracy ≥ and $ ≤) by strong-model generation = none. Efficient improvement claimable = **False**.

## 2. All policies (p11_eval, n = 300)

Costs are reported separately and never converted into each other. A Bedrock call is **not** equivalent to a local 7B call.

| Policy | Accuracy | Local calls | Bedrock calls | Local tokens | Bedrock tokens | Bedrock $/task | Bedrock latency ms/task | Escalation |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| oracle(A,S1,S2) | 0.813 [0.767, 0.857] (n=300) | 4.00 | 0.00 | 0 | 0 | 0.00000 | 0 | — |
| strong_ASC_kmax3[DeepSeek V3.2] | 0.810 [0.763, 0.853] (n=300) | 0.00 | 2.08 | 0 | 2229 | 0.00188 | 13415 | — |
| strong_ASC_kmax3[gpt-oss-120b] | 0.810 [0.763, 0.853] (n=300) | 0.00 | 2.07 | 0 | 2555 | 0.00135 | 3695 | — |
| strong_ASC_kmax3_lenient[DeepSeek V3.2] | 0.810 [0.763, 0.853] (n=300) | 0.00 | 2.08 | 0 | 2229 | 0.00188 | 13415 | — |
| strong_ASC_kmax3_lenient[gpt-oss-120b] | 0.810 [0.763, 0.853] (n=300) | 0.00 | 2.07 | 0 | 2555 | 0.00135 | 3695 | — |
| strong_SC3_majority[DeepSeek V3.2] | 0.810 [0.763, 0.853] (n=300) | 0.00 | 3.00 | 0 | 3174 | 0.00265 | 18816 | — |
| strong_SC3_majority[gpt-oss-120b] | 0.810 [0.763, 0.853] (n=300) | 0.00 | 3.00 | 0 | 3659 | 0.00194 | 5340 | — |
| strong_SC3_majority_lenient[DeepSeek V3.2] | 0.810 [0.763, 0.853] (n=300) | 0.00 | 3.00 | 0 | 3174 | 0.00265 | 18816 | — |
| strong_SC3_majority_lenient[gpt-oss-120b] | 0.810 [0.763, 0.853] (n=300) | 0.00 | 3.00 | 0 | 3659 | 0.00194 | 5340 | — |
| strong_ASC_kmax3_lenient[Mistral Large 3] | 0.807 [0.760, 0.850] (n=300) | 0.00 | 2.05 | 0 | 2206 | 0.00144 | 3733 | — |
| strong_SC3_majority_lenient[Mistral Large 3] | 0.807 [0.760, 0.850] (n=300) | 0.00 | 3.00 | 0 | 3220 | 0.00210 | 5425 | — |
| strong_direct[DeepSeek V3.2] | 0.797 [0.750, 0.840] (n=300) | 0.00 | 1.00 | 0 | 1053 | 0.00087 | 6236 | — |
| strong_direct[gpt-oss-120b] | 0.797 [0.750, 0.843] (n=300) | 0.00 | 1.00 | 0 | 1225 | 0.00065 | 1838 | — |
| strong_direct_lenient[DeepSeek V3.2] | 0.797 [0.750, 0.840] (n=300) | 0.00 | 1.00 | 0 | 1053 | 0.00087 | 6236 | — |
| strong_direct_lenient[gpt-oss-120b] | 0.797 [0.750, 0.843] (n=300) | 0.00 | 1.00 | 0 | 1225 | 0.00065 | 1838 | — |
| strong_direct_lenient[Mistral Large 3] | 0.790 [0.743, 0.837] (n=300) | 0.00 | 1.00 | 0 | 1073 | 0.00070 | 1835 | — |
| AMTV[Qwen3-32B] | 0.777 [0.730, 0.823] (n=300) | 3.08 | 0.54 | 3373 | 720 | 0.00034 | 861 | 0.27 |
| AMTV[gpt-oss-120b] | 0.773 [0.723, 0.820] (n=300) | 3.09 | 0.54 | 3388 | 887 | 0.00050 | 1653 | 0.27 |
| AMTV[Mistral Large 3] | 0.773 [0.723, 0.820] (n=300) | 3.10 | 0.54 | 3411 | 739 | 0.00044 | 1117 | 0.27 |
| AMTV[DeepSeek V3.2] | 0.770 [0.720, 0.817] (n=300) | 3.11 | 0.54 | 3427 | 697 | 0.00050 | 2394 | 0.27 |
| AMTV[Gemma 3 27B] | 0.763 [0.713, 0.810] (n=300) | 3.07 | 0.54 | 3364 | 703 | 0.00017 | 1648 | 0.27 |
| ASC_kmax5_frozen | 0.760 [0.713, 0.807] (n=300) | 2.30 | 0.00 | 2380 | 0 | 0.00000 | 0 | — |
| AMTV[Mistral-7B] | 0.757 [0.707, 0.803] (n=300) | 3.68 | 0.00 | 4202 | 0 | 0.00000 | 0 | 0.27 |
| fixed_SC_k3 | 0.750 [0.700, 0.797] (n=300) | 3.00 | 0.00 | 3106 | 0 | 0.00000 | 0 | — |
| fixed_SC_k5 | 0.747 [0.700, 0.793] (n=300) | 5.00 | 0.00 | 5178 | 0 | 0.00000 | 0 | — |
| resample_no_SV(B6) | 0.747 [0.697, 0.793] (n=300) | 3.27 | 0.00 | 3586 | 0 | 0.00000 | 0 | — |
| AMTV[Qwen2.5-7B] | 0.743 [0.693, 0.793] (n=300) | 3.56 | 0.00 | 4033 | 0 | 0.00000 | 0 | 0.27 |
| single | 0.727 [0.677, 0.773] (n=300) | 1.00 | 0.00 | 1034 | 0 | 0.00000 | 0 | — |
| executor_alone | 0.700 [0.647, 0.750] (n=300) | 2.00 | 0.00 | 2254 | 0 | 0.00000 | 0 | — |
| strong_ASC_kmax3[Mistral Large 3] | 0.670 [0.617, 0.720] (n=300) | 0.00 | 2.35 | 0 | 2327 | 0.00155 | 4237 | — |
| strong_SC3_majority[Mistral Large 3] | 0.670 [0.617, 0.720] (n=300) | 0.00 | 3.00 | 0 | 3220 | 0.00210 | 5425 | — |
| strong_direct[Mistral Large 3] | 0.543 [0.483, 0.597] (n=300) | 0.00 | 1.00 | 0 | 1073 | 0.00070 | 1835 | — |

## 3. Exploratory contrasts (uncorrected, labelled exploratory)

| Contrast | Estimate |
|---|---|
| AMTV[DeepSeek V3.2]_minus_ASC | 0.010 [-0.017, 0.037] (n=300) |
| AMTV[DeepSeek V3.2]_minus_B6_resample_no_SV | 0.023 [0.000, 0.047] (n=300) |
| AMTV[DeepSeek V3.2]_minus_strong_ASC_kmax3[DeepSeek V3.2] | -0.040 [-0.077, -0.003] (n=300) |
| AMTV[DeepSeek V3.2]_minus_strong_ASC_kmax3_lenient[DeepSeek V3.2] | -0.040 [-0.077, -0.003] (n=300) |
| AMTV[DeepSeek V3.2]_minus_strong_SC3_majority[DeepSeek V3.2] | -0.040 [-0.077, -0.003] (n=300) |
| AMTV[DeepSeek V3.2]_minus_strong_SC3_majority_lenient[DeepSeek V3.2] | -0.040 [-0.077, -0.003] (n=300) |
| AMTV[DeepSeek V3.2]_minus_strong_direct[DeepSeek V3.2] | -0.027 [-0.067, 0.013] (n=300) |
| AMTV[DeepSeek V3.2]_minus_strong_direct_lenient[DeepSeek V3.2] | -0.027 [-0.067, 0.013] (n=300) |
| AMTV[Gemma 3 27B]_minus_ASC | 0.003 [-0.027, 0.033] (n=300) |
| AMTV[Gemma 3 27B]_minus_B6_resample_no_SV | 0.017 [-0.007, 0.040] (n=300) |
| AMTV[gpt-oss-120b]_minus_ASC | 0.013 [-0.013, 0.043] (n=300) |
| AMTV[gpt-oss-120b]_minus_B6_resample_no_SV | 0.027 [0.000, 0.053] (n=300) |
| AMTV[gpt-oss-120b]_minus_strong_ASC_kmax3[gpt-oss-120b] | -0.037 [-0.073, 0.000] (n=300) |
| AMTV[gpt-oss-120b]_minus_strong_ASC_kmax3_lenient[gpt-oss-120b] | -0.037 [-0.073, 0.000] (n=300) |
| AMTV[gpt-oss-120b]_minus_strong_SC3_majority[gpt-oss-120b] | -0.037 [-0.073, 0.000] (n=300) |
| AMTV[gpt-oss-120b]_minus_strong_SC3_majority_lenient[gpt-oss-120b] | -0.037 [-0.073, 0.000] (n=300) |
| AMTV[gpt-oss-120b]_minus_strong_direct[gpt-oss-120b] | -0.023 [-0.060, 0.013] (n=300) |
| AMTV[gpt-oss-120b]_minus_strong_direct_lenient[gpt-oss-120b] | -0.023 [-0.060, 0.013] (n=300) |
| AMTV[Mistral-7B]_minus_ASC | -0.003 [-0.027, 0.020] (n=300) |
| AMTV[Mistral-7B]_minus_B6_resample_no_SV | 0.010 [-0.007, 0.027] (n=300) |
| AMTV[Qwen2.5-7B]_minus_ASC | -0.017 [-0.047, 0.010] (n=300) |
| AMTV[Qwen2.5-7B]_minus_B6_resample_no_SV | -0.003 [-0.033, 0.027] (n=300) |
| AMTV[Mistral Large 3]_minus_ASC | 0.013 [-0.013, 0.040] (n=300) |
| AMTV[Mistral Large 3]_minus_B6_resample_no_SV | 0.027 [0.003, 0.050] (n=300) |
| AMTV[Mistral Large 3]_minus_strong_ASC_kmax3[Mistral Large 3] | 0.103 [0.053, 0.153] (n=300) |
| AMTV[Mistral Large 3]_minus_strong_ASC_kmax3_lenient[Mistral Large 3] | -0.033 [-0.073, 0.003] (n=300) |
| AMTV[Mistral Large 3]_minus_strong_SC3_majority[Mistral Large 3] | 0.103 [0.053, 0.153] (n=300) |
| AMTV[Mistral Large 3]_minus_strong_SC3_majority_lenient[Mistral Large 3] | -0.033 [-0.073, 0.003] (n=300) |
| AMTV[Mistral Large 3]_minus_strong_direct[Mistral Large 3] | 0.230 [0.173, 0.290] (n=300) |
| AMTV[Mistral Large 3]_minus_strong_direct_lenient[Mistral Large 3] | -0.017 [-0.057, 0.023] (n=300) |
| AMTV[Qwen3-32B]_minus_ASC | 0.017 [-0.010, 0.047] (n=300) |
| AMTV[Qwen3-32B]_minus_B6_resample_no_SV | 0.030 [0.007, 0.057] (n=300) |
| strong_ASC_kmax3[DeepSeek V3.2]_minus_ASC | 0.050 [0.013, 0.090] (n=300) |
| strong_ASC_kmax3[gpt-oss-120b]_minus_ASC | 0.050 [0.010, 0.090] (n=300) |
| strong_ASC_kmax3[Mistral Large 3]_minus_ASC | -0.090 [-0.137, -0.040] (n=300) |
| strong_ASC_kmax3_lenient[DeepSeek V3.2]_minus_ASC | 0.050 [0.013, 0.090] (n=300) |
| strong_ASC_kmax3_lenient[gpt-oss-120b]_minus_ASC | 0.050 [0.010, 0.090] (n=300) |
| strong_ASC_kmax3_lenient[Mistral Large 3]_minus_ASC | 0.047 [0.007, 0.087] (n=300) |
| strong_SC3_majority[DeepSeek V3.2]_minus_ASC | 0.050 [0.013, 0.090] (n=300) |
| strong_SC3_majority[gpt-oss-120b]_minus_ASC | 0.050 [0.010, 0.090] (n=300) |
| strong_SC3_majority[Mistral Large 3]_minus_ASC | -0.090 [-0.137, -0.040] (n=300) |
| strong_SC3_majority_lenient[DeepSeek V3.2]_minus_ASC | 0.050 [0.013, 0.090] (n=300) |
| strong_SC3_majority_lenient[gpt-oss-120b]_minus_ASC | 0.050 [0.010, 0.090] (n=300) |
| strong_SC3_majority_lenient[Mistral Large 3]_minus_ASC | 0.047 [0.007, 0.087] (n=300) |
| strong_direct[DeepSeek V3.2]_minus_ASC | 0.037 [-0.007, 0.077] (n=300) |
| strong_direct[gpt-oss-120b]_minus_ASC | 0.037 [-0.003, 0.077] (n=300) |
| strong_direct[Mistral Large 3]_minus_ASC | -0.217 [-0.277, -0.160] (n=300) |
| strong_direct_lenient[DeepSeek V3.2]_minus_ASC | 0.037 [-0.007, 0.077] (n=300) |
| strong_direct_lenient[gpt-oss-120b]_minus_ASC | 0.037 [-0.003, 0.077] (n=300) |
| strong_direct_lenient[Mistral Large 3]_minus_ASC | 0.030 [-0.013, 0.073] (n=300) |

## 4. Pareto frontiers (accuracy vs cost axis)

- **cloud_calls:** ASC_kmax5_frozen, AMTV[Qwen3-32B], strong_direct[DeepSeek V3.2], strong_ASC_kmax3[gpt-oss-120b]
- **cloud_tokens:** ASC_kmax5_frozen, AMTV[DeepSeek V3.2], AMTV[Qwen3-32B], strong_direct[DeepSeek V3.2], strong_ASC_kmax3[DeepSeek V3.2]
- **latency:** ASC_kmax5_frozen, AMTV[Qwen3-32B], strong_direct[gpt-oss-120b], strong_ASC_kmax3[gpt-oss-120b]
- **usd:** ASC_kmax5_frozen, AMTV[Gemma 3 27B], AMTV[Qwen3-32B], strong_direct[gpt-oss-120b], strong_ASC_kmax3[gpt-oss-120b]

## 5. Generation validity (prompt-only JSON; D-077)

| Model | Runs | Invalid output | Recovered by lenient parse (sensitivity) | Terminations |
|---|---:|---:|---:|---|
| DeepSeek V3.2 | 900 | 3 | 0 | {'completed': 897, 'invalid_output': 3} |
| gpt-oss-120b | 900 | 18 | 0 | {'completed': 882, 'invalid_output': 18} |
| Mistral Large 3 | 900 | 226 | 222 | {'completed': 674, 'invalid_output': 226} |

Primary rows score invalid output as failure, as in P7–P11. `_lenient` rows re-parse invalid replies with `json.loads(strict=False)`, which tolerates raw control characters only, and score them with the official evaluators. They are a sensitivity analysis only (D-077).

