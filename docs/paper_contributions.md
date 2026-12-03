# Paper contributions: evidence-based assessment (P9)

Supersedes `paper/contributions.md` (P0 candidates), which is kept for history.

**Inputs:**
- evidence: `docs/p7_results.md`, `docs/p8_integrated_analysis.md`;
- prior work: `docs/p9_novelty_matrix.md`;
- statistical review: `docs/p9_statistical_review.md`.

## Contributions with sufficient evidence

| # | Contribution | Evidence class | Wording constraint |
|---|---|---|---|
| C1 | A placebo-controlled counterfactual protocol for inter-agent faults: deterministic, type-matched, reference-validated corruption with invalid-candidate accounting; identity, placebo and fault branches from the same frozen source; task-level paired inference; local preregistration and an execution gate | Method (implemented, audited) | Paired design, sign-flip tests and Holm are established (2610.15459). The new elements are the placebo reference arm and per-branch semantic validation, framed as "not found in the work we reviewed" |
| C2 | Confirmatory effects: validated F2 corruption lowers success vs placebo by .157 at executor→verifier and .070 at planner→executor (Holm-significant) | Confirmatory (P7) | One model, one chain, GSM8K and HotpotQA. Location and domain contrasts are descriptive |
| C3 | Context redundancy masks information loss: F1 × context interaction .266; F1 under full context null; clean restriction cost .000 | Confirmatory key secondary | A sensitivity difference between systems |
| C4 | Identity replay understates perturbation noise roughly ten-fold (≥ .985 agreement vs .11–.18 placebo flips). The noise is symmetric here, so the conclusions are invariant to the reference arm | Exploratory, large n (P7 data + P8) | Do not claim the placebo "corrected" the estimates. It was a passed robustness check |
| C5 | The rewriting verifier is a failure channel: clean degradation .227; .468 when supporting reasoning is corrupted; −.115 accuracy vs no verifier on new tasks | P7 descriptive + P8 exploratory | Harmful correction is established in prior work. This is a quantification under controlled faults for one verifier prompt |

## Contributions with partial or negative evidence (report as findings, not claims)

| Topic | Result |
|---|---|
| Budget-constrained selective recovery | Risk-aware policy +.06 [.02, .10] at B2, mainly by avoiding damage. Below the no-verifier arm. Oracle .775 |
| Damage prediction | Not achieved (AUROC ≈ .5). Open problem |
| Detection-only / continuous verifiers | No accuracy gain; weak detection; poor calibration |
| Multi-role vs single-agent | Single and SC3 beat every multi-role configuration in this setup |

## Not claimed

- Any "first".
- Generality across models: cross-model validation was **BLOCKED**.
- Autonomous or heterogeneous multi-agent systems.
- Code-domain fault effects.
- Long-horizon tasks.

## P10 update (2026-12-02)

See `docs/p10_novelty_update.md`. Summary of the changes:
- **C2–C4** are now replicated across Qwen2.5-7B and Mistral-7B (frozen plan, unchanged).
- **C5** is qualified as prompt- and pairing-dependent.
- **Selective recovery** is partially supported: +.060 [.020, .100] over no verifier at +2 calls, driven by a same-model resample.
- **Cross-model** is no longer blocked: two 7B families, with a serving-version confound.

## P11 update (2026-12-03)

See `docs/p11_novelty_update.md`, which is generated from `results/tables/p11/p11_analysis.json`. Summary of the changes:
- **C6** is added: a matched-budget, fault-injected evaluation of a non-rewriting adaptive multi-tier verification design. It carries a negative headline against adaptive self-consistency.
- Every AMTV component is established prior work and is **not** claimed.

## P12 update (2026-12-03)

See `docs/p12_final_report.md`, rendered from `results/tables/p12/p12_analysis.json`. Summary of the changes:
- **C7 is added (negative headline, follow-up on the P11 tasks):**
  - larger Bedrock verifier backbones select better on identical frozen pairs, but this is not Holm-significant;
  - they do not make AMTV beat adaptive self-consistency;
  - strong-model direct generation or adaptive self-consistency is at least as accurate per provider dollar.
- **C6 is strengthened:** the P11 limitation is not explained by verifier size.
- **Not claimed:** a parameter-count scaling law; an efficient system improvement; any confirmatory P12 effect.
