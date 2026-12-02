# Follow-up proposal: risk-aware learning for budget-constrained recovery in multi-agent LLM systems

Status: **design only.** No training was run, and none is authorized.

Inputs:
- P8 B04/B05 results (`docs/p8_recovery_report.md`, `docs/p8_risk_prediction_report.md`), which report what single-step policies achieve;
- the P6 §12 logging schema.

## 1. Problem

After a multi-role chain produces an answer, a controller decides whether and how to spend extra inference on recovery. The controller works under two kinds of uncertainty:
- **unreliable verification:** the verifier both misses errors and damages correct answers;
- **uncertain failure state:** whether the current answer is wrong, and why, is hidden.

The contribution is to learn decisions that trade **recovery gain against recovery-induced damage** under hard budgets. It is not generic orchestration.

## 2. Formulation

| Element | Definition |
|---|---|
| Hidden state | Correctness of the current answer; fault presence, type and location (injected or natural); task difficulty |
| Observable state `x_t` | Task domain; current role / step; verifier decision and whether it changed the answer; detection-only confidence; logprob P(correct) of the candidate and the final; disagreement among sampled candidates (once paid for); lengths and token counts; remaining call/token budget; previous actions. **Never** references, fault labels or task IDs |
| Actions | KEEP, STOP (abstain), REVERIFY (1 call), RETRY_EXECUTOR (2), REPLAN (3); later RESAMPLE-k with vote, ESCALATE (stronger verifier model) |
| Transitions | Executing an action yields a new candidate / final and new signals. Stochastic through sampling; the true answer stays fixed |
| Reward | Terminal: +1 correct, 0 wrong, `r_abstain` for STOP. Per-step: −λ_c·calls − λ_t·tokens. **Harmful-recovery penalty:** −κ when an action turns a correct answer wrong, with κ > 0 tuned to the deployment's regression tolerance |
| Budgets | Hard per-episode call cap B ∈ {0, 1, 2, 3, 5} and a token cap. Infeasible actions are masked |
| Stopping | KEEP and STOP are terminal. The episode ends when the budget is exhausted |

## 3. Algorithm ladder (simplest first)

1. **Contextual bandit (single step).** P8 shows that a single decision after B3 already captures the action set. Start with LinUCB / Thompson sampling and offline IPS/DR evaluation, using exact logged outcomes for all actions (P8 design), so policy values are unbiased without importance weights.
2. **Constrained bandit:** Lagrangian on expected cost; a chance constraint on the degradation rate.
3. **Offline RL (multi-step)** only if multi-step policies beat the best single-step policy on dev. Candidates: fitted Q-iteration / CQL with a behaviour policy logged with known propensities.
4. **DQN / PPO** only with a simulator built from logged action outcomes, plus a live-environment check on held-out tasks. PPO is the last resort because of sample cost.

## 4. Data

- **Available:** P8 provides 400 states with one logged outcome per action (KEEP, REVERIFY, RETRY, REPLAN), plus signals, on dev/eval splits. P7 provides 10K branches, but with no recovery actions (and it is the confirmatory test set, so it is never used for training).
- **Missing coverage:**
  - multi-step sequences (action after action);
  - repeated draws per action (variance per state);
  - RESAMPLE-k with voting;
  - fault-bearing states with recovery actions. P8 states are natural errors only; the P7 fault branches have no recovery actions.
- **Required collection:**
  - ≥ 3 draws per (state, action);
  - two-step sequences on a stratified subset;
  - recovery actions on fault branches built over P8-split sources, never P7;
  - a known stochastic logging policy with propensities recorded at decision time (P6 §12 schema).

## 5. Evaluation

- **Environments:**
  - **Training:** P8 dev plus new training tasks.
  - **Independent test:** new held-out tasks from the same pools, disjoint by construction.
- **Generalization:**
  - **Cross-domain:** train on GSM8K, test on HotpotQA, and the reverse.
  - **Cross-model:** a verifier and/or executor from another family. This is BLOCKED until a model is available (`docs/p9_cross_model_design.md`).
- **Baselines:**
  - no recovery;
  - always-X;
  - the best fixed action within budget;
  - logprob / confidence threshold policies;
  - the tuned initial-budget baseline (SeVRA);
  - matched-compute resampling;
  - the P8 risk-aware logistic-regression policy;
  - the oracle upper bound.
- **Metrics:**
  - success;
  - recovery P(correct | wrong);
  - degradation P(wrong | correct);
  - net gain;
  - calls, tokens and latency;
  - the Pareto frontier;
  - constraint violation rates.

## 6. Risks

- The learned policy may not beat simple thresholds. P8 shows how much headroom exists, measured as the oracle gap.
- Logged single draws make oracle and value estimates noisy.
- Distribution shift between natural and injected errors.
- Reward hacking via STOP. Mitigations: report coverage, and fix `r_abstain` in advance.
