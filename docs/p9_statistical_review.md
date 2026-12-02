# P9-B03: final statistical consolidation

Confirmatory evidence (P7) and exploratory evidence (P8, and re-analyses of P7 data) are kept separate throughout.

## 1. Assumptions and procedures

| Issue | P7 (confirmatory) | P8 (exploratory) |
|---|---|---|
| Unit / clustering | Task. Pairs averaged within task; equal task weights. Repetition and severity clustering handled inside the task mean | Task-cluster bootstrap for all rates and differences. States are nested in tasks (R = 2) |
| Test | Sign-flip permutation on task means (exact under symmetric null; 100,000 Monte Carlo draws; p floor 1e-5) | Bootstrap CIs only; no hypothesis tests claimed |
| CI | Percentile task bootstrap (B = 10,000). With 164–200 tasks, percentile intervals are adequate. Coverage was not simulated | Percentile task bootstrap (B = 2,000) |
| Multiplicity | Holm over {H1, H2}. S1 at its own α .05, outside the family. All other secondaries unadjusted and labelled | None. Many comparisons were made, so CIs excluding 0 are hypothesis-generating only |
| Missing data | 0 unscored. 22 invalid / 20 rejected branches scored as failures (frozen rule). The unscored-as-success bound was unchanged | 0 unscored |
| Effect sizes | Absolute differences in success probability (percentage points). Clean-qualified estimates are larger (.306 / .176) but condition on identity success | Absolute accuracy differences |

## 2. Threats reviewed

- **Selection bias.**
  - P7 tasks came from outcome-independent P2 sampling.
  - Branch applicability depends on the content of the source messages (operators and validators), never on outcomes.
  - The analysis population is therefore "tasks whose clean messages contain a valid corruption target": 182/200 at L2 and 164/200 at L1.
  - Generalization to tasks without such targets is not claimed.
- **Training/test leakage.** P8 policies, thresholds and predictors were tuned on `p8_dev` only and scored once on `p8_eval`, with no task overlap. P7 data were never used for tuning.
- **Mutation validity.** Every executed fault branch passed the reference-based validator. 7,820 invalid candidates were rejected before execution. Validity is semantic and per branch, but only at the level of the rules: no human audit of the P7 sample was done.
- **Measurement.**
  - Propagation labels are text-based, with coverage .97–.98. Paraphrased propagation may be missed.
  - Correctness uses GSM8K numeric exact match and HotpotQA EM. EM under-credits paraphrased answers.
- **Domain coverage.** The effects are driven by GSM8K (H1 math .259 vs QA .032). HotpotQA effects are small and were not separately tested.
- **Model generalizability.**
  - One 7B model, one prompt family, one homogeneous chain.
  - **Cross-model validation is BLOCKED** (D-056).
  - The multi-role prompts were format-qualified, not accuracy-optimised, which plausibly disadvantages the multi-role arms in P8-B03.
- **External validity.** These are short-horizon, single-answer tasks with a fixed 3-role chain. Long-horizon tool use and autonomous heterogeneous agents are not covered.
- **Exploratory multiplicity in P8.** About 100 reported comparisons. The risk-aware policy gain (+.06 [.02, .10]) is one of two CIs excluding 0 among about 12 policy-by-budget cells.
- **Single logged draws.** P8 action outcomes are single draws per state, so the oracle is optimistic.

## 3. Claims: kept, qualified, removed

| Claim | Decision |
|---|---|
| Validated factual corruption lowers chain success vs a matched placebo at both handoffs (H1 .157, H2 .070) | **Keep (confirmatory)**, scoped to this system and these domains |
| Effects are larger at executor→verifier than planner→executor | **Qualify:** descriptive. No pre-registered location test. The CIs overlap only slightly (.112–.202 vs .031–.109) |
| Effects are concentrated in math | **Qualify:** descriptive point estimates; no domain CIs in the frozen output |
| Context redundancy masks information loss (S1 interaction .266) | **Keep (pre-registered key secondary)** |
| Placebo reference changes conclusions | **Remove.** It did not. Keep instead: "identity replay understates perturbation noise; placebo churn is symmetric" |
| A rewriting verifier damages correct answers; corrupted reasoning doubles the damage | **Keep:** P7 descriptive (large n) plus P8 replication; magnitude specific to this verifier prompt |
| Continuous / detection-only verifiers improve reliability | **Remove** (not supported) |
| Multi-agent workflows underperform single agents | **Qualify:** exploratory, one model and prompt family; "in this configuration" only |
| Selective recovery yields a net gain under budget | **Qualify:** exploratory, small (+.06), below the no-verifier arm |
| Recovery damage is predictable | **Remove** (not supported; AUROC ≈ .5) |
| Any "first" claim | **Remove** |
