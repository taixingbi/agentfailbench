# P12-B06: cost analysis (Bedrock and local)

Written for the project owner and reviewers. Times are ET; machine logs stay in UTC. Every number is rendered from result files by `scripts/p12_reports.py`.

Dollar figures are ledger sums over **every** attempt, including retries and failures. A failed attempt with unknown usage is charged at its worst-case reservation. Prices: `configs/p12/bedrock_models.yaml`. Two models are budgeted at an **unverified upper bound** (no us-east-1 row on the pricing page), so their $ are upper bounds too.

## 1. Actual Bedrock totals by model (all stages)

| Model | Price status | Attempts | Failed | Input tokens | Output tokens (incl. reasoning) | $ | Median latency ms | p95 latency ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `deepseek.v3.2` | verified_page | 2268 | 0 | 2,259,776 | 303,006 | 1.9616 | 3447.4 | 13862.8 |
| `google.gemma-3-27b-it` | verified_page | 1368 | 0 | 1,542,938 | 93,780 | 0.3905 | 2348.6 | 7769.7 |
| `mistral.mistral-large-3-675b-instruct` | verified_page | 2268 | 0 | 2,374,313 | 300,995 | 1.6386 | 1639.7 | 4235.1 |
| `openai.gpt-oss-120b-1:0` | upper_bound_unverified | 2266 | 6 | 2,384,567 | 832,280 | 1.7655 | 2102.1 | 4826.1 |
| `qwen.qwen3-32b-v1:0` | upper_bound_unverified | 1368 | 0 | 1,556,523 | 116,349 | 0.8041 | 1460.2 | 2252.3 |
| **Total** | | **9,538** | 6 | 10,118,117 | 1,646,410 | **6.56** | | |

## 2. Estimate vs actual

- **Pre-approval plan** (`plan.json`, budget-limited scope): 4,468 calls; worst case $20.27; expected $10.7.
- **Executed** (widened scope per D-072/D-073: all five models in B05, three strong generators): 9,538 Bedrock attempts, **$6.56**.
- **Local GPU:** 572 calls (Mistral-7B matched-pair verifier, gpu-node-2). Local compute is not priced.
- **Runaway guard** ($400 / 30,000 calls per ledger) was never approached. There was no budget stop and no reduction.

## 3. Per-task cost of policies (p11_eval)

| Policy | Accuracy | Bedrock $/task | Bedrock calls/task | Bedrock tokens/task | Local calls/task | Bedrock latency ms/task |
|---|---|---:|---:|---:|---:|---:|
| oracle(A,S1,S2) | 0.813 [0.767, 0.857] (n=300) | 0.00000 | 0.00 | 0 | 4.00 | 0 |
| ASC_kmax5_frozen | 0.760 [0.713, 0.807] (n=300) | 0.00000 | 0.00 | 0 | 2.30 | 0 |
| AMTV[Mistral-7B] | 0.757 [0.707, 0.803] (n=300) | 0.00000 | 0.00 | 0 | 3.68 | 0 |
| fixed_SC_k3 | 0.750 [0.700, 0.797] (n=300) | 0.00000 | 0.00 | 0 | 3.00 | 0 |
| fixed_SC_k5 | 0.747 [0.700, 0.793] (n=300) | 0.00000 | 0.00 | 0 | 5.00 | 0 |
| resample_no_SV(B6) | 0.747 [0.697, 0.793] (n=300) | 0.00000 | 0.00 | 0 | 3.27 | 0 |
| AMTV[Qwen2.5-7B] | 0.743 [0.693, 0.793] (n=300) | 0.00000 | 0.00 | 0 | 3.56 | 0 |
| single | 0.727 [0.677, 0.773] (n=300) | 0.00000 | 0.00 | 0 | 1.00 | 0 |
| executor_alone | 0.700 [0.647, 0.750] (n=300) | 0.00000 | 0.00 | 0 | 2.00 | 0 |
| AMTV[Gemma 3 27B] | 0.763 [0.713, 0.810] (n=300) | 0.00017 | 0.54 | 703 | 3.07 | 1648 |
| AMTV[Qwen3-32B] | 0.777 [0.730, 0.823] (n=300) | 0.00034 | 0.54 | 720 | 3.08 | 861 |
| AMTV[Mistral Large 3] | 0.773 [0.723, 0.820] (n=300) | 0.00044 | 0.54 | 739 | 3.10 | 1117 |
| AMTV[gpt-oss-120b] | 0.773 [0.723, 0.820] (n=300) | 0.00050 | 0.54 | 887 | 3.09 | 1653 |
| AMTV[DeepSeek V3.2] | 0.770 [0.720, 0.817] (n=300) | 0.00050 | 0.54 | 697 | 3.11 | 2394 |
| strong_direct[gpt-oss-120b] | 0.797 [0.750, 0.843] (n=300) | 0.00065 | 1.00 | 1225 | 0.00 | 1838 |
| strong_direct_lenient[gpt-oss-120b] | 0.797 [0.750, 0.843] (n=300) | 0.00065 | 1.00 | 1225 | 0.00 | 1838 |
| strong_direct_lenient[Mistral Large 3] | 0.790 [0.743, 0.837] (n=300) | 0.00070 | 1.00 | 1073 | 0.00 | 1835 |
| strong_direct[Mistral Large 3] | 0.543 [0.483, 0.597] (n=300) | 0.00070 | 1.00 | 1073 | 0.00 | 1835 |
| strong_direct[DeepSeek V3.2] | 0.797 [0.750, 0.840] (n=300) | 0.00087 | 1.00 | 1053 | 0.00 | 6236 |
| strong_direct_lenient[DeepSeek V3.2] | 0.797 [0.750, 0.840] (n=300) | 0.00087 | 1.00 | 1053 | 0.00 | 6236 |
| strong_ASC_kmax3[gpt-oss-120b] | 0.810 [0.763, 0.853] (n=300) | 0.00135 | 2.07 | 2555 | 0.00 | 3695 |
| strong_ASC_kmax3_lenient[gpt-oss-120b] | 0.810 [0.763, 0.853] (n=300) | 0.00135 | 2.07 | 2555 | 0.00 | 3695 |
| strong_ASC_kmax3_lenient[Mistral Large 3] | 0.807 [0.760, 0.850] (n=300) | 0.00144 | 2.05 | 2206 | 0.00 | 3733 |
| strong_ASC_kmax3[Mistral Large 3] | 0.670 [0.617, 0.720] (n=300) | 0.00155 | 2.35 | 2327 | 0.00 | 4237 |
| strong_ASC_kmax3[DeepSeek V3.2] | 0.810 [0.763, 0.853] (n=300) | 0.00188 | 2.08 | 2229 | 0.00 | 13415 |
| strong_ASC_kmax3_lenient[DeepSeek V3.2] | 0.810 [0.763, 0.853] (n=300) | 0.00188 | 2.08 | 2229 | 0.00 | 13415 |
| strong_SC3_majority[gpt-oss-120b] | 0.810 [0.763, 0.853] (n=300) | 0.00194 | 3.00 | 3659 | 0.00 | 5340 |
| strong_SC3_majority_lenient[gpt-oss-120b] | 0.810 [0.763, 0.853] (n=300) | 0.00194 | 3.00 | 3659 | 0.00 | 5340 |
| strong_SC3_majority_lenient[Mistral Large 3] | 0.807 [0.760, 0.850] (n=300) | 0.00210 | 3.00 | 3220 | 0.00 | 5425 |
| strong_SC3_majority[Mistral Large 3] | 0.670 [0.617, 0.720] (n=300) | 0.00210 | 3.00 | 3220 | 0.00 | 5425 |
| strong_SC3_majority[DeepSeek V3.2] | 0.810 [0.763, 0.853] (n=300) | 0.00265 | 3.00 | 3174 | 0.00 | 18816 |
| strong_SC3_majority_lenient[DeepSeek V3.2] | 0.810 [0.763, 0.853] (n=300) | 0.00265 | 3.00 | 3174 | 0.00 | 18816 |

## 4. Pareto frontiers

- **cloud_calls:** ASC_kmax5_frozen, AMTV[Qwen3-32B], strong_direct[DeepSeek V3.2], strong_ASC_kmax3[gpt-oss-120b]
- **cloud_tokens:** ASC_kmax5_frozen, AMTV[DeepSeek V3.2], AMTV[Qwen3-32B], strong_direct[DeepSeek V3.2], strong_ASC_kmax3[DeepSeek V3.2]
- **latency:** ASC_kmax5_frozen, AMTV[Qwen3-32B], strong_direct[gpt-oss-120b], strong_ASC_kmax3[gpt-oss-120b]
- **usd:** ASC_kmax5_frozen, AMTV[Gemma 3 27B], AMTV[Qwen3-32B], strong_direct[gpt-oss-120b], strong_ASC_kmax3[gpt-oss-120b]

## 5. Caveats

- Pricing and latency vary over time, and Bedrock latency includes queueing. The figures were measured in one evening window (ET).
- Reasoning tokens are billed inside `outputTokens`. Models that reason (gpt-oss-120b) cost more per call at a similar verdict.
- Local 7B calls ran on owned GPUs with no metered price. They are not converted to $.

