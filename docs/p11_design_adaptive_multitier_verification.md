# P11 proposed design: Adaptive Multi-Tier Verification (AMTV)

**Status:** **DESIGN ONLY.** Not implemented, not executed, not authorized. Prepared 2026-12-02 (ET) at the end of P10.

## 1. Motivation: what P7–P10 established

1. A **rewriting** verifier is a failure channel:
   - It damages 20–40% of correct candidates (Qwen .203–.252; Mistral .40–.50).
   - It lowers accuracy relative to no verifier in every same-model and weak-checks-strong configuration (P7, P8, P10-B03).
2. Harm is **prompt-dependent.** A verifier told to restate the question and revise only with quoted evidence cuts harm to .10 and is net-neutral (P10-B04). It is still not net-positive.
3. Verification helps only when the checker is **stronger** than the solver (M3: +.055 eval, +.06 dev).
4. The only reliable runtime signal for **which** answer is right is agreement with an **independent same-model resample** (AUROC ≈ .85). Logprob scores, prompted confidence and a weaker model's opinion were not (P10-B05).
5. Gains come from **selecting among existing answers**, not from generating new ones. Selection over {executor, verifier, resample} gives +.06 [.02, .10] at +2 calls. Retry, replan and reverify are all harmful (P10-B06).
6. Sequential RL is not justified yet. The problem is single-step selection with a cost on gathering evidence (P10-B07).

**Design principle:** verify by **selecting with independent evidence, escalating only on disagreement**. Never let a verifier overwrite an answer without corroboration.

## 2. Reference: LLM-as-a-Verifier (Kwok et al., arXiv:2607.05391v2)

Read in P5 [FT for pp. 1–6, 11–16, 24–26; §4 numbers PFT]; see `docs/p5_verifier_extension_design.md` §1.

| LLM-as-a-Verifier element | Use in AMTV | Caveat |
|---|---|---|
| Continuous score = expectation over score-token probabilities (Eq. 3.1) | Strong-tier **pairwise** preference between two disagreeing answers, from score-token expectations (Yes/No or 1–k scale) | Our single-candidate first-token Yes/No scores were weak and poorly calibrated (P8 ECE ≈ .35; P10 AUROC ≈ .62). The paper's gains are on pairwise trajectory comparison, which must be tested on our short answers |
| Pairwise Bradley–Terry preferences; budgeted Probabilistic Pivot Tournament (O(Nk)) | When a tier yields ≥ 3 candidate answers, select by pairwise tournament instead of a rewrite | With N ≤ 4 candidates, PPT reduces to all-pairs. The value is the pairwise selector, not the tournament |
| Repeated evaluations K, criteria decomposition C, granularity G | Strong tier: K ∈ {1, 3} as a budget knob | Each K costs calls; it must be compared with spending the same calls on resampling |
| App. A: uncertainty-guided adaptive compute is future work | AMTV *is* an adaptive allocation scheme, triggered by disagreement | **No novelty claim follows from their future-work list.** Selective verification under budgets exists for single agents (SeVRA, AVA) |
| No answer rewriting, no multi-agent pipelines | AMTV keeps verification non-rewriting and studies it in a multi-role chain | — |

## 3. Architecture

```
Tier 0  executor answer A0 (planner→executor; 2 calls)
          │
Tier 1  LIGHT VERIFIER (≤ 1 call): independent same-model resample A1 (sees the task only)
          ├─ key(A1) == key(A0)  → STOP, return A0              (agreement: cheap accept)
          └─ disagreement        → escalate
Tier 2  STRONG VERIFIER (1–K calls): non-rewriting pairwise selector between A0 and A1
          (strengthened-verifier prompt, v1-p10v-s2 style; score-token expectation per answer,
           pairwise; optionally a stronger model when available)
          ├─ clear preference (|Δscore| ≥ τ, τ fit on dev) → return the preferred answer
          └─ unclear → Tier 3
Tier 3  SELECTIVE RECOVERY (≤ 1–2 calls): one more independent resample A2 → majority over
          {A0, A1, A2}; ties → A0. STOP (abstain) available as an explicit option.
```

**Light verifier candidates** (compared as arms):
- (L-a) same-model independent resample (P10 best signal);
- (L-b) a non-rewriting detection-only check of A0;
- (L-c) a first-token logprob score (cheapest; expected weak).

**Strong verifier variants** (compared as arms):
- (S-a) the strengthened rewriting verifier, restricted to *choosing* between A0 and A1;
- (S-b) a pairwise score-token selector (LLM-as-a-Verifier style);
- (S-c) a stronger model, when one is authorized and available (M3 direction).

**Hard rule:** no tier may output a *new* answer that is not corroborated, i.e. not equal under the answer key to an independent answer. This prevents the P7/P8 rewrite-harm channel by construction.

## 4. Hypotheses (pre-registration targets for P11; exploratory until frozen)

- **H11-1 (primary):** at an average budget ≤ +1.5 calls over the 2-call base, AMTV accuracy exceeds:
  - no verifier;
  - **self-consistency at matched average calls**, the key baseline;
  - always-strong-verifier.
- **H11-2:** AMTV's damage rate P(wrong | A0 correct) ≤ .05, against ≥ .10 for always-verify (strengthened) and ≈ .20 (v1).
- **H11-3:** disagreement-triggered escalation spends ≤ 40% of the strong-tier calls of always-escalate, with no loss in accuracy beyond a pre-set margin (non-inferiority, δ = .02).
- **Secondary:**
  - pairwise score-token selector (S-b) vs strengthened-verifier selector (S-a);
  - calibration of tier decisions;
  - cross-domain transfer of τ.

## 5. Experimental design

| Item | Plan |
|---|---|
| Tasks | A new P11 split, disjoint from pilot / P7 / P8 / P10: 150 dev + 150 eval per domain (GSM8K, HotpotQA), outcome-independent |
| Models | Qwen2.5-7B (solver and verifiers). Mistral-7B as a weak-solver case with a Qwen strong verifier (the M3 direction). A stronger model only if authorized |
| Arms | No verifier · always light · always strong (S-a, S-b) · self-consistency k = 2, 3 · single agent · AMTV (L-a × S-a/S-b) · AMTV without Tier 3 · oracle |
| Budgets | Average extra calls ∈ {0.5, 1, 1.5, 2, 3}, via thresholds fit on dev (cost–accuracy frontier). Hard per-task cap of 4 extra calls |
| Logging | P6 §12 schema: state, available actions, action, propensity (ε-randomized escalation on 10% of dev states), costs, lineage. Ground truth stored separately |
| Analysis | Task-level paired differences with sign-flip tests and task bootstrap. Holm over H11-1 to H11-3. Frontier with CIs. Fitting on dev only |
| Faults | Replicate on P7-style F2-L2 corrupted candidates (reusing frozen upstream messages): does AMTV catch corruptions without rewriting? |
| Power | From P10 pilot task-level SDs. Detecting +.04 vs self-consistency at α .05 likely needs ≥ 250 eval tasks (to be computed in a P11 power block) |
| Budget estimate | ≈ 12–16K calls: dev + eval states × arms, with shared logged evidence (each state logs A0, up to 3 resamples, S-a, S-b) |

## 6. Gates and risks

- **G11 criteria:** protocol frozen before eval; P7–P10 unchanged; no ground truth in policies; the self-consistency baseline included; negative results reported.
- **Risks:**
  - AMTV may not beat self-consistency at matched calls. That would be an informative negative: "verification adds nothing beyond resampling".
  - Pairwise score-token selection may be weak on short answers.
  - The engine-version confound between nodes.
