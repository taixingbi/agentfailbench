# P11 novelty and contribution update (related-work matrix delta)

This supersedes the affected rows of `docs/paper_contributions.md` and `docs/p10_novelty_update.md`. Literature tags follow `docs/p11_literature_review.md`.

| Component | Status in the literature | P11 evidence | Claim status |
|---|---|---|---|
| Disagreement-triggered escalation (weak → strong) | Established: AutoMix [ABS], Cheap-Check [ABS], cascades | Disagreement AUROC (A wrong) 0.791 Qwen and 0.725 Mistral (eval) | **Not claimed.** Used as a component |
| Score-token expectation verifier (SV2) | Established: LLM-as-a-Verifier [FT: 2607.05391] | Did not win dev selection for either model; non-functional on Mistral under the single-token request | **Not claimed.** Negative replication note at 7B |
| Adaptive self-consistency | Established | The bar to beat: H11-1 -0.017 [-0.047, 0.010] (n=300) (AMTV − ASC) | Baseline |
| Non-rewriting selection removes verifier damage | Related: SCoRe Δc→i [PFT], DISC [PFT]; P7–P10 here | H11-2 0.114 [0.062, 0.171] (n=210) (B4 damage − AMTV damage) | **Supported** (confirmatory within P11). Mechanism, not novelty |
| Fault robustness of adaptive verification, placebo-controlled | Not found in the work we reviewed | H11-3 0.080 [0.031, 0.130] (n=265) (DID) | **Supported** (P11); narrow candidate contribution |
| Same-size pairwise judge tier adds value over a third sample | Mixed in the literature (Variation in Verification [ABS]) | -0.003 [-0.033, 0.027] (n=300) Qwen, 0.000 [-0.027, 0.027] (n=300) Mistral (exploratory) | **Not supported** (negative finding) |
| L3/L4 locations (verifier input, control-plane) | Control-plane faults: AgentChaos-style transport injection | L3 copy-only; L4 simulation only | Descriptive. L4 is not presented as a semantic failure |

## Contribution list after P11

- **C1–C5:** unchanged from P10 (see `docs/p10_novelty_update.md`).
- **C6 (P11, narrow):**
  - Under matched budgets and placebo-controlled handoff faults, a non-rewriting, selection-only multi-tier design avoids most of the damage the rewriting verifier does and is more fault-robust.
  - It does **not** beat adaptive self-consistency.
  - Its same-size judge tier adds no accuracy over an extra sample.
  - Reported as a matched-budget evaluation with a negative headline, not as a new method.

## Not claimed

- A new verification method; any "first".
- Production readiness.
- Generality beyond two 7B models and two short-answer datasets.

