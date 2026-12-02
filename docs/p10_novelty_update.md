# P10 novelty update

This update is based on P10 evidence. No new literature search was done in P10; the comparison base is `docs/p9_novelty_matrix.md`.

## Changes to the contribution status (supersedes the affected rows of `docs/paper_contributions.md`)

| Contribution | P9 status | P10 evidence | New status |
|---|---|---|---|
| C2: placebo-controlled semantic fault effects at two handoffs | Confirmatory, one model | Frozen plan replicates on Mistral (H1 .109, H2 .122) | **Strengthened:** replicated across two 7B families. The location ordering and domain pattern are model-specific |
| C3: context redundancy masks information loss | Confirmatory key secondary | Interaction .125 on Mistral (Qwen .266) | **Strengthened:** replicated; magnitude is model-dependent |
| C4: identity replay understates perturbation noise; placebo churn is symmetric | Exploratory, one model | Mistral churn .177, symmetric | **Strengthened** |
| C5: the rewriting verifier is a failure channel | Supported (v1 prompt) | Harm on both models with v1; reduced to net ≈ 0 by a stricter prompt; harmful in weak-checks-strong pairings | **Qualified:** prompt- and pairing-dependent. Do not present it as a general property of LLM verification |
| Budget-constrained selective recovery | Partial (P8: +.06 after B3, below no verifier) | P10: +.060 [.020, .100] vs **no verifier** at +2 calls, driven by a same-model resample | **Partially supported**, with a precise mechanism. It overlaps with self-consistency, which was not run at matched calls in the pilot |
| Damage prediction | Not supported | Disagreement direction is predictable only via a same-model resample | **Narrowed:** the "which answer" signal exists; damage from *generated* actions remains unpredictable and the actions harmful |
| Cross-model generalization | BLOCKED | Mistral replication and heterogeneous verification | **Partially addressed:** two 7B families, homogeneous plus one heterogeneous pairing, with a serving-version confound |

## New candidate findings (exploratory; framed as "not found in the work we reviewed")

- **Direction-dependent heterogeneous verification on identical frozen candidates.** A weak verifier on a strong executor is very harmful (−.32). A strong verifier on a weak executor helps slightly (+.055).
- **Independent solving vs candidate-conditioned checking on the same states.** Independent agreement is the stronger signal (AUROC .890 vs .677), with mild anchoring.
- **Separation of what helps in selective recovery.** Selection among independent answers helps; generating new answers via retry, replan or reverify hurts.

## Overlap to state explicitly

- Self-consistency and majority voting are established. The resample-driven gain is closely related to them.
- Harmful self-correction and its prompt sensitivity are established in the single-agent literature (DISC, SCoRe, SeVRA).
- Pairwise and continuous verification scoring is established (LLM-as-a-Verifier). AMTV (P11) builds on it and claims no novelty for it.
