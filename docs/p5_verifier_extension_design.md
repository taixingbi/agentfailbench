# P5: verifier-extension design (candidate E5). Not implemented, not executed

Date: 2026-12-02. Status: **candidate design** for P6 review. It needs its own protocol and authorization.
- The E0 verifier and the P4/P5 protocols are unchanged.
- No continuous verifier is implemented in P5.

## 1. Source: LLM-as-a-Verifier (arXiv:2607.05391v2) [FT]

Kwok, Li, Atreya, Liu, Jiang, Finn, Pavone, Stoica, Mirhoseini (Stanford, UC Berkeley, NVIDIA), v2 7 Jul 2026.

**Retrieval** (authorized by P5 §9):
- The PDF was retrieved on 2026-12-02. I inspected these PDF pages directly: 1–6 (abstract, §1–§3 incl. Eq. 3.1–3.2 and the Probabilistic Pivot Tournament), 11–16 (§5.2–§9) and 24–26 (end of references, **Appendix A**, B.1).
- §4 (verification scaling) was read through Fig. 4 on p. 3 and the retrieval agent's reading of the HTML. §4's in-text numbers are tagged [PFT] below.
- Pages 7–10 and 17–23 were not inspected directly.

| Item | What the paper does (verbatim phrases in quotes) | Tag |
|---|---|---|
| §3 continuous scoring | The verifier "computes the expectation over the distribution of scoring token logits to generate continuous scores": `R(x,τ) = 1/(CK) Σ_c Σ_k Σ_g p_θ(v_g∣x,c,τ) φ(v_g)` (Eq. 3.1), normalized to [0,1]. Scores are extracted for **two trajectories in one pairwise prompt** ("Trajectory A … Trajectory B", 1–20 scale) and turned into Bradley–Terry preferences (Eq. 3.2) | [FT] |
| §3 selection | Probabilistic Pivot Tournament: ring pass, top-k pivots, then pivot comparisons. This reduces pairwise verifications "from O(N²) to O(Nk)", that is, a **budgeted selection** among N candidates | [FT] |
| §4 scaling | Three axes: granularity G, repeated evaluations K, criteria decomposition C. Pairwise accuracy on Terminal-Bench V2 trajectories rises 73.1 → 77.5% (G 1 → 20), 74.7 → 77.5% (K 1 → 16), and to 78.3% with three criteria ensembled (Fig. 4) | [FT] (figure); in-text details [PFT] |
| §5 results | Best-of-N selection over N = 3–5 agent trajectories: Terminal-Bench V2 86.5%, SWE-Bench Verified 78.2%, RoboRewardBench 87.4%, MedAgentBench 73.3% | [FT] |
| §6 progress | Value-Order Correlation (Spearman, step index vs. prefix score): 0.848 (successful) vs 0.769 (failed) on Terminal-Bench V2, 0.966 on RoboReward. Rollback via the extension is motivation, not an evaluation | [FT] |
| §7 dense RL reward | DSRL-SAC on LIBERO (≈1.8× sample efficiency; final 0.76 vs 0.69) and GRPO on MATH with Qwen3-8B (≈1.1×) | [FT] |
| App. A | (1) needs scoring-token logits; (2) "repeated evaluation could be replaced with an adaptive compute allocation strategy guided by the verifier's own uncertainty"; (3) RL "limited to single-turn settings; extending it to multi-turn RL … is a promising direction for future work" | [FT] |
| Not in the paper (as inspected) | **No** answer-rewriting verifier (it scores and selects only). **No** multi-agent pipeline or inter-agent error propagation. **No** fault injection. **No** recovery policy. Budget appears only as selection cost (PPT) and as future-work adaptive allocation | [FT] for the pages read; for pages not inspected, per the retrieval agent's full-HTML reading |

## 2. Direct relevance to this project

| Our question | Relevance | Caution |
|---|---|---|
| Detection-only verification | The paper's verifier never rewrites; it scores. E0 (D-036) and P4 show our **rewriting** verifier causes C→I transitions. A score-only verifier removes that channel by construction | Removing rewriting also removes repair (I→C 4/26 in E0) |
| Continuous verifier scoring | Eq. 3.1 gives a ready, training-free score for a single candidate. With logprobs on our vLLM server, it is implementable without a closed API (App. A limitation 1 does not bind) | The paper's scores are **pairwise-prompted** and validated on agent trajectories, not on single short answers (GSM8K/HotpotQA). Calibration on our tasks is unknown |
| Selective revision | Thresholding a continuous score gives a natural gate: revise only below τ. This targets our P4 finding that `revise` hits correct answers | The thresholds must be fixed before outcomes (dev only) |
| Adaptive verification budget | App. A names uncertainty-guided adaptive compute as **future work**. Our budget-constrained recovery (direction C) is adjacent | **No novelty claim** follows from a "future work" sentence (P5 §9). A broader search is required before P6 |
| Recovery-policy learning | §7 shows dense verifier rewards help single-turn RL. Multi-turn credit assignment is future work | No training or RL in this project phase |

## 3. Candidate E5 design (separating verification, selection and rewriting)

**Fixed:** model, planner and executor prompts, sampling, sources (B3 planner→executor traces), and P5 fault branches (F2, L1/L2) plus identity controls.

Only the **post-candidate stage** varies:

| Arm | Verification signal | Candidate selection | Answer rewriting |
|---|---|---|---|
| V0 rewriting (E0 contract) | Discrete decision (accept / revise / reject) | — | Yes: the verifier emits the answer on `revise` |
| V1 detection-only | Discrete accept/reject, no answer field (new prompt, schema without `answer`) | Keep the candidate on accept; abstain or fall back on reject (policy pre-registered) | **No** |
| V2 continuous score | Eq. 3.1-style expectation over score tokens (single-candidate prompt, G fixed, K = 1, C = 1) | Threshold τ fixed on dev | **No** |
| V3 selective revision | V2 score | Below τ: one executor re-generation with the verifier rationale (budget 1 call); above τ: keep | Only by the executor, only below τ |

- **Endpoints, each on clean and on fault branches:** C→I, I→C, net TSR, and fault detection (AUROC of the V2 score for injected vs. identity branches). Also false acceptance and false rejection under both denominators (P4 §5), plus calls and tokens per run.
- **Comparisons:** V1 − V0 (does removing rewriting remove degradation?); V2 detection AUROC vs V1 (does continuity help detection?); V3 − V0 at matched calls (does selective revision improve net TSR under the budget?).
- **Prerequisites (not done):** a logprob-enabled request path. vLLM supports `logprobs`, but **this changes the request contract** and needs its own qualification. Also needed: new prompts for V1–V3, developed on dev tasks only; and a power analysis, using `docs/p5_main_study_sizing.md` as the template.
- **Exclusions:** no RL, no multi-turn training, and no novelty claim until the pre-P6 literature update.
