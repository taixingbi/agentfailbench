# P12 final scientific report: stronger-verifier scaling validation

Written for the project owner and reviewers. Times are ET; machine logs stay in UTC. Every number is rendered from result files by `scripts/p12_reports.py`.

## 1. Outcome in one paragraph

P12 asked whether P11's negative finding (the strong-verifier tier adds nothing over a third sample, and AMTV does not beat adaptive self-consistency) is specific to 7B verifiers. Five substantially larger Bedrock models (Gemma 3 27B, Qwen3-32B, gpt-oss-120b, Mistral Large 3, DeepSeek V3.2) and a local Mistral-7B re-judged the **identical** frozen P11 disagreement pairs with the frozen P11 prompts. The P11 controller was replayed unchanged. **The larger verifiers are better selectors.** On one-correct eval pairs they reached 0.792–0.854 vs 0.625 (Qwen2.5-7B) and 0.604 (Mistral-7B), with lower harmful-selection rates. These paired gains are not significant after Holm correction (n = 48 one-correct pairs). **End to end, the P11 negative finding persists.** AMTV with the dev-selected strong verifier (gpt-oss-120b) reached 0.773 [0.723, 0.820] (n=300) vs ASC 0.760 [0.713, 0.807] (n=300) (H12-2 0.013 [-0.017, 0.043] (n=300), Holm p = 0.587774). **Spending the provider budget on generation was at least as good:** gpt-oss-120b answering directly reached 0.797 [0.750, 0.843] (n=300) at one call, and its own ASC 0.810 [0.763, 0.853] (n=300). **Under injected faults,** larger verifiers reduced AMTV's placebo-controlled damage (0.049 [0.017, 0.084] (n=154) → 0.011–0.021), but the frozen contrast H12-5 was 0.033 [0.001, 0.064] (n=154) (Holm p = 0.14967). Efficient system improvement claimable: **False**. Total cloud cost: **$6.56** for 9,538 Bedrock attempts.

## 2. Research questions

| Question | Answer (evidence) |
|---|---|
| Do more capable verifier backbones select better? | **Descriptively yes; not confirmatory.** H12-1 +0.167–0.229; smallest Holm p = 0.0627 (`p12_verifier_qualification.md`) |
| Do they improve end-to-end accuracy? | **Not significantly.** vs local-7B AMTV: H12-3 0.030 [0.007, 0.057] (n=300), Holm p = 0.14452. vs ASC: H12-2 0.013 [-0.017, 0.043] (n=300) (`p12_scaling_results.md`) |
| Is buying verification better than buying generation? | **No evidence that it is.** H12-4 -0.023 [-0.060, 0.013] (n=300). The point estimate favours direct generation (not significant), which costs $0.00065/task with no local calls (`p12_cost_analysis.md`) |
| Are stronger verifiers more fault-robust? | **Descriptively yes; not confirmatory.** H12-5 0.033 [0.001, 0.064] (n=154), Holm p = 0.14967. L2 answer-corruption success 0.719 [0.637, 0.793] (n=135) (7B) vs 0.830–0.859 (`p12_failure_injection_results.md`) |
| Does the P11 negative finding persist at higher verifier capability? | **Yes** (protocol §6 rule on H12-2) |

## 3. What this changes in the paper

- **P7 (confirmatory), P10 (cross-model replication) and P11 (adaptive verification):** conclusions unchanged.
- **P12 is added as Section 11d**, with an abstract paragraph, a limitation and a conclusion bullet. It strengthens P11's negative headline: the limitation is not verifier size. The gain from verification is capped by escalation frequency and by the candidate pool, and generation from the stronger model is the better use of the same provider.
- **Not claimed:** any scaling law; any efficient system improvement; any confirmatory P12 effect (no frozen contrast survives Holm).

## 4. Blocks, timing and resources (ET)

| Block | ETA | Start | End | Status | Bedrock calls | Input tok | Output tok | $ |
|---|---|---|---|---|---:|---:|---:|---:|
| B01 Bedrock preflight | 10–15 min | 21:29 | 21:48:27 | PASS | 20 | 11,522 | 5,283 | 0.0118 |
| B02 Bedrock adapter | 15–25 min | 21:37 | 21:52 | PASS | 0 | 0 | 0 | 0.0000 |
| B03 Strong-verifier qualification (dev) + local Mistral-7B matched pairs | 20–40 min | 21:48:51 | 21:54 | PASS | 1,240 | 1,662,160 | 220,941 | 0.9672 |
| B04 Verifier scaling comparison (eval SV + strong generation) | 30–60 min | 21:50:08 | 22:14:14 | PASS | 3,510 | 3,440,631 | 704,505 | 2.5872 |
| B05 Failure-injection validation | 30–60 min | 21:57:57 | 22:14:36 | PASS | 4,768 | 5,003,804 | 715,681 | 2.9942 |
| B06 Accuracy–cost and scaling analysis | 10–20 min | 21:58 | 22:20 | PASS | 0 | 0 | 0 | 0.0000 |
| B07 Paper integration and G12 | 15–30 min | 22:20 | 22:26 | PASS | 0 | 0 | 0 | 0.0000 |

**Totals:** 9,538 Bedrock calls, $6.56. 572 local GPU calls (gpu-node-2; traffic clean). The runaway guard was never approached. There were no downloads and no IAM, quota, billing or serving changes. Root credentials were used by owner decision (D-072).

## 5. Deviations and confounds

- **D-072:** root credentials and no monetary ceiling (owner authorization). D-073: protocol frozen and scope widened.
- **D-075:** freeze and H12-1 metric = the P11 freeze metric. D-076: 6 gpt-oss-120b verdicts were reasoning-only at the frozen 2,048 tokens; they are failures and count as unresolved.
- **D-077:** prompt-only JSON produced a large format effect in Mistral Large 3 generation; it is reported with a lenient-parse sensitivity analysis. Debug-run disclosure.
- **D-078:** presentation fixes (oracle excluded from the Pareto frontiers; Bedrock-only latency; $ precision). Primaries unchanged.
- **Confounds:**
  - provider and model family;
  - the same P11 tasks (follow-up, not an independent sample);
  - no logprobs (SV2 excluded);
  - reasoning tokens differ by model;
  - two of five prices are unverified upper bounds;
  - pricing and latency vary at runtime;
  - the two local servers run different vLLM versions.

## 6. Artefacts

`docs/p12_protocol.md`, `p12_bedrock_preflight.md`, `p12_cost_estimate.md`, `p12_verifier_qualification.md`, `p12_scaling_results.md`, `p12_failure_injection_results.md`, `p12_cost_analysis.md`, `p12_g12_report.md`. Figures and tables: `paper/figures/p12/`. Data: `results/tables/p12/` (`p12_analysis.json`, `frozen_p12.json`, `plan.json`, `p12_audit.json`, checksums). Code: `models/bedrock_client.py`, `scripts/p12_*.py`.

