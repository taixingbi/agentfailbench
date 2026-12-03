# P11 literature review and comparison matrix (P11-B01)

Date: 2026-12-02 (ET). All reading was done by retrieval agents.

**Tags:**
- **[V]:** read verbatim on the original page.
- **[ABS]:** arXiv abstract page only.
- **[S]:** model-extracted summary of unread text. Re-check before citing.

## 1. Verified sources (this block)

| Work | Bibliographic record (verified) | What it establishes |
|---|---|---|
| **LLM-as-a-Verifier** | Kwok, Li, Atreya, Liu, Jiang, Finn, Pavone, Stoica, Mirhoseini. arXiv:2607.05391 v2 (7 Jul 2026). No venue on arXiv. [V: §1–3.2, §4.1–4.3, §5–8] | See the detail rows below |
| **When to Trust the Cheap Check: Weak and Strong Verification for Reasoning** | Kiyani, Noorani, Pappas, Hassani. arXiv:2602.17633 v1 (19 Feb 2026). No venue. [ABS] | Weak (cheap internal checks such as self-consistency) vs strong (user/human) verification. Optimal accept/reject/defer policies have a **two-threshold structure**; calibration and sharpness govern the value of weak verifiers; an online algorithm controls incorrect acceptance and rejection. "Strong" means human verification here, not a larger model |
| **AutoMix** | Aggarwal, Madaan, Anand, Potharaju, Mishra, et al. (13 authors). arXiv:2310.12963 v5 (19 Jan 2025). NeurIPS 2024 (self-reported in arXiv comments). [ABS] | Few-shot **self-verification** of a small model's output, then a POMDP router escalates to a larger model. Over 50% cost reduction at comparable performance |
| **Variation in Verification** | Zhou, Xu, Zhou, Singh, Gui, Joty. arXiv:2509.17995 v2 (14 Apr 2026). ICLR 2026 (self-reported). [ABS] | Generative verifiers across 12 benchmarks and 14 open models. Easy problems are verified more reliably. **Weak generators' errors are easier to detect.** Verification ability tracks the verifier's own solving ability, and strong verifiers sometimes add little over weak ones |
| **SELENE: Selective and Evidence-Weighted LLM Debating** | **Not found.** Three arXiv searches (exact title, key phrase, "SELENE debate") returned no match | Not cited; the source of this reference needs checking |
| **SCoRe** | Kumar et al. arXiv:2409.12917 v2 (verified in P9). The venue is not shown on arXiv | Multi-turn RL self-correction; reports Δi→c and Δc→i (harmful correction) |
| **Multi-agent message corruption and propagation** | arXiv:2610.15459, 2609.36855, 2611.31063 (ErrPropBench), 2608.06790 (AgentChaos, ASE '26), 2608.29228. Verified in P6/P9 (`docs/p9_novelty_matrix.md`) | Paired fault vs clean runs; message-boundary injection; upstream override; clustered statistics |

**LLM-as-a-Verifier, section by section:**

| Section | Content |
|---|---|
| §3.2 | Pairwise prompt with `<score_A>`/`<score_B>` tags on a 1–20 scale. The continuous reward is the expectation over score-token probabilities (Eq. 3.1), averaged over C criteria and K repeats, then normalized. Bradley–Terry preference via σ(R_i − R_j) (Eq. 3.2). The prompt text is internally inconsistent: letter vs integer scale |
| §4.1 granularity | G = 1 → 20 raises pairwise accuracy from 73.1% to 77.5% (Terminal-Bench 2.0). Discrete judges tie often |
| §4.2 repeats | K = 1 → 16 raises it from 74.7% to 77.5%, diminishing because of correlated biases. A K = 1 continuous verifier matches a K = 16 discrete judge |
| §4.3 criteria | Specification, Output and Errors, averaged: 78.3% vs 75.2–76.4% for single criteria |
| §7 | Dense RL rewards: about 1.8× sample efficiency (LIBERO), about 1.1× (MATH, GRPO) |
| Position bias | A ring pass places each candidate in both slots |
| Appendix A [S] | Uncertainty-guided adaptive compute is future work |
| Appendix B.6 [S] | For logit-restricted models, a closed model writes reasoning plus a discrete score, and an open verifier's score-token logprobs give the continuous reward |

## 2. Comparison matrix

| Element | Status | Source | P11 use |
|---|---|---|---|
| Continuous score-token verification | **Established** | LLM-as-a-Verifier | Adopted as SV2 (1–9 digits; our endpoints expose top-20 logprobs). Not claimed |
| Pairwise comparison with position counterbalancing | **Established** | LLM-as-a-Verifier (ring pass) | Adopted: both orders for every SV call |
| Criteria decomposition | **Established** | LLM-as-a-Verifier §4.3 | Adopted as SV3 (4 criteria; prompted integers, not logprobs) |
| Weak → strong escalation, two-threshold accept/defer | **Established** | Cheap-Check (theory, human strong verifier); AutoMix (self-verification + router) | Adopted as disagreement-triggered escalation. Not claimed |
| Self-consistency / independent resampling | **Established** | (classic; P10 evidence) | Light verifier and the ASC baseline |
| Verifier capability vs generator strength | **Existing finding** | Variation in Verification; our P10 M2/M3 result agrees | Motivates the strong-verifier qualification and heterogeneous configurations |
| Harmful correction (C→I) | **Existing finding** | SCoRe, DISC, SeVRA; P7–P10 | Measured as a primary outcome (H11-2) |
| Multi-agent message corruption with paired controls | **Established** | 2610.15459, 2609.36855, ErrPropBench | Methodological base |
| **Placebo-referenced fault effects in a multi-tier verification architecture, by component location (L1–L3) and redundancy (one copy vs all copies)** | **Candidate differentiation** (not found in the work reviewed) | — | H11-3, §8 of the protocol |
| **Matched-budget comparison of adaptive verification against adaptive self-consistency, with damage accounting and faults** | **Candidate differentiation** (narrow; AutoMix and Cheap-Check compare cost, not this pairing under faults) | — | H11-1, H11-2 |
| New P11 RQs | RQ1–RQ5 (`docs/p11_protocol.md` §1) | — | — |

**Not claimed as novel:** continuous scoring, adaptive verification, independent sampling, multi-tier verification, or escalation.
