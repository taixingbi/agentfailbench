# P10-B02: cross-model replication of the frozen P7 study on Mistral-7B-Instruct-v0.3

**Status:** cross-model replication. The frozen `main-study-v1` analysis plan, record extractor, protocol v2, tasks, prompts (v1), sampling and seeds were applied **unchanged**. Only the model differs. The config diffs are in `block_tracking.jsonl` (P10-B01).

**Sources:**
- `results/tables/p10/replication/p10_confirmatory.json` (frozen-plan output);
- `results/tables/p10/p10_replication.json` (comparison).

**Confound:** gpu-node-2 runs vLLM 0.34.0, gpu-node-1 runs 0.17.1.

## 1. Execution (gpu-node-2; times ET, 2026-12-02)

| | Value |
|---|---|
| Sources | 600/600, 7:59–8:19 AM. Invalid output 0.78% (verifier 2.3%). Audit ok, 0 unscored |
| Branches | 12,000 planned, **9,442 executable** (Qwen: 10,019). 8:19–10:03 AM. **14,769 calls** (dry run 14,777). Traffic clean (Δ = own calls) |
| Terminations | 7,305 completed, 225 invalid output (1.5% of calls), **1,912 rejected** (the Mistral verifier's "reject", scored as failure under the frozen rule) |
| Integrity | `inject-audit` ok: lineage 9,442; 0 label and 0 reference-canary hits; deterministic re-plan; 14,769 contexts ok. Frozen-plan output byte-identical on rerun |

## 2. Primary hypotheses under the frozen decision rule

| | Qwen (P7) | **Mistral (P10)** | Replicates? | Qwen − Mistral, common tasks |
|---|---|---|---|---|
| **H1** F2 executor→verifier, placebo − fault | .157 [.112, .202] (182 tasks) | **.109 [.073, .147]** (185 tasks), Holm p 2e-5 | **Yes** | +.046 [−.013, .105] (181 tasks) |
| **H2** F2 planner→executor, placebo − fault | .070 [.031, .109] (164 tasks) | **.122 [.086, .158]** (164 tasks), Holm p 2e-5 | **Yes** | −.051 [−.105, .002] (161 tasks) |
| Clean − fault (H1 / H2) | .150 / .067 | .091 / .112 | — | — |
| Clean − placebo (H1 / H2) | −.007 / −.007 | −.014 [−.039, .010] / −.003 [−.031, .024] | — | — |

**Mistral sensitivity analyses:**

| | H1 | H2 |
|---|---|---|
| S1 only | **.037 [−.002, .076]** (CI includes 0) | .109 [.071, .147] |
| S2 only | .163 [.118, .209] | .133 [.080, .188] |
| P0a-only reference | .102 | .127 |
| Clean-qualified sources | .270 | .225 |
| GSM8K / HotpotQA | .085 / .137 | .105 / .142 |

## 3. Key secondary S1 (F1 × context)

| | Qwen | Mistral |
|---|---|---|
| F1 effect, full context | −.023 | .030 [−.025, .088] |
| F1 effect, restricted | .248 | .165 [.107, .225] |
| **Interaction** | .266 | **.125 [.038, .211]**, replicates |
| Interaction, solvable only | .276 | .165 [.071, .262] |
| Restriction cost, clean | .000 | .005 [−.033, .043] |

Qwen − Mistral interaction on common tasks: **.155 [.035, .272]**. The mechanism replicates, with a smaller magnitude.

## 4. Placebo and verifier

- **Placebo correctness churn:** Mistral .177 [.151, .203] vs Qwen .133 [.115, .151]. Net clean − placebo is ≈ 0 for both.
- **Verifier-induced degradation, C→I | C:**

  | Branch type | Mistral | Qwen |
  |---|---:|---:|
  | Identity L2 | **.396** | .227 |
  | Placebo L2 | .363 | .224 |
  | F2 L2 | .500 | .468 |

  The Mistral verifier repairs few wrong candidates (I→C .05–.12).

## 5. What replicates and what does not

**Replicates across model families:**
- semantic factual corruption at both handoffs lowers success beyond a matched placebo (H1, H2);
- context redundancy masks information loss (S1);
- placebo churn is symmetric (no bias);
- the rewriting verifier damages correct answers.

**Does not replicate (descriptive contrasts; none were pre-registered):**
1. **Location ordering.** Qwen: L2 > L1. Mistral: L1 ≥ L2. The Mistral H1 effect is driven by S2, the corrupted answer itself. Corrupting a non-answer reasoning value (S1) has no detectable effect on Mistral.
2. **Domain pattern.** Qwen's effects were concentrated in GSM8K. Mistral's are larger in HotpotQA.
3. **S1 magnitude.** The interaction is about half the size on Mistral.

Non-replication of these descriptive patterns is reported as a result. It does not affect the replicated primary conclusions.
