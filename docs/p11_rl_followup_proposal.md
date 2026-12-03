# P11 follow-up proposal: learning when to buy verification (design only)

Status: **design only.** No training was run, and none is authorized.

This proposal extends `docs/rl_followup_design.md` (P8) and `docs/p10_rl_feasibility.md` (P10) with what P11 measured. The numbers it relies on are in:
- `docs/p11_matched_budget_comparison.md`;
- `docs/p11_controller_feasibility.md`;
- `docs/p11_light_verifier_report.md`;
- `docs/p11_strong_verifier_report.md`.

## 1. What P11 changes about the problem

1. **Agreement between independent samples is the informative signal.** Same-model disagreement detects a wrong executor answer far better than the chain's direct verifier (B03).
   - An effective policy must decide whether to **buy** the signal, by sampling again.
   - It must also decide what to do once disagreement is observed.
2. **The expensive tier did not pay for itself.** Under the frozen protocol, the pairwise strong verifier (non-rewriting, counterbalanced) added no accuracy over a third independent sample, at a higher token cost. This held for both models (exploratory contrast).
   - A learned policy should therefore treat "escalate to a judge" as an arm that **might** be worth buying only in specific contexts. It is not a default.
3. **Self-consistency with early stopping (ASC) is the bar.** On Qwen, ASC was at least as accurate as AMTV-sep at fewer calls (H11-1 not supported).
   - Any learned controller must be compared against ASC at matched calls **and** matched tokens.
4. **Selecting among disagreeing candidates is the hard part.** A dev-trained logistic selector reached only modest AUROC on eval and did not beat the fixed rule. The data scale (tens of disagreement states per model) is far too small for learning.

## 2. Formulation: a constrained contextual bandit, not sequential RL

| Element | Definition |
|---|---|
| Context x | Domain; executor answer key and view statistics (length, numeric or entity type); the prior agreement history inside the episode; the remaining call and token budget. **Never** references, fault labels, severities or task IDs |
| Arms (per step) | STOP(current); SAMPLE(+1 independent candidate); JUDGE(pair) using a non-rewriting pairwise judge; ABSTAIN |
| Episode | At most 4 steps under a hard call cap B ∈ {1,…,4}; infeasible arms are masked |
| Reward | Terminal +1 if correct, 0 if wrong, r_abs for abstention; −λ_c per call and −λ_t per token |
| Safety constraint | P(final wrong given the executor answer was correct) ≤ δ. This is a chance constraint on *damage*, which P7–P11 showed to be the main failure of verification |
| Baselines | ASC (k_max ∈ {3, 4, 5}), fixed SC, the AMTV fixed rule, NoVerifier, oracle-over-pool (upper bound) |

Sequential RL (DQN/PPO) remains unjustified. Episodes are 1–3 decisions long, and the transitions are draws of independent samples.

## 3. Data requirements before any learning claim

- **Randomized logging policy** with recorded propensities, e.g. ε-uniform over feasible arms. The P11 pools are exhaustive (S1–S5 per task), so off-policy evaluation of SAMPLE arms is possible offline. JUDGE arms need logged judge outputs on all candidate pairs.
- **Scale:**
  - at least 2,000 training tasks per domain (P11 has 200 dev tasks);
  - a fresh held-out split;
  - a second model family for transfer.
- **Matched-token accounting:** server-reported tokens per arm, already available in the P11 logs.

## 4. Evaluation plan

1. **Primary:** learned policy minus ASC at matched mean calls, using a task-paired sign-flip test and bootstrap CI.
2. **Safety:** damage rate given a correct executor answer, against the δ constraint, with a one-sided upper confidence bound.
3. **Robustness:** re-run the P11 L1/L2 placebo-controlled injection matrix with the learned policy in place of AMTV.
4. **Negative control:** a policy trained on shuffled contexts must not beat ASC.

## 5. Risks and stop rules

- If the learned policy does not beat ASC at matched calls on held-out data, report it as negative and stop.
- No claim of novelty for bandit-based adaptive sampling: related adaptive-compute and cascade methods exist [ABS: AutoMix 2310.12963; Cheap-Check 2602.17633].
- Remote compute requires new explicit authorization. This proposal requests none.
