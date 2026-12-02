# P8-B04: budget-constrained selective recovery (EXPLORATORY)

**Setup:**
- 400 decision states = P8 B3 runs (reps 0–1). Every action was executed once from every state, so all 400 states are complete-case.
- **Actions:**

  | Action | Extra calls | Outcome |
  |---|---:|---|
  | KEEP | 0 | B3 final |
  | REVERIFY | 1 | fresh-seed verifier on the frozen candidate |
  | RETRY_EXECUTOR | 2 | fresh-seed executor + verifier from the frozen plan |
  | REPLAN | 3 | an independent B3 run |
  | STOP | 0 | abstain |

- **Fitting and scoring:** policies and thresholds were fitted on dev (100 tasks) and scored once on eval (100 tasks, 200 states).
- **Controller inputs:** observable signals only. Features are checked against a forbidden-name list (no references, labels or IDs).
- **Source of numbers:** `results/tables/p8/p8_analysis.json` → `b04`.
- The logprob signal costs one short extra call (max_tokens 1). It is included in `extra_calls` for the signal-based policies.

**Eval results** (no recovery = .540 at every budget):

| Budget | Policy | Success [95% CI] | Net gain vs KEEP [95% CI] | Recovery P(✓ \| F wrong) | Degradation P(✗ \| F correct) | Extra calls |
|---|---|---|---|---:|---:|---:|
| 1 | always REVERIFY (= best fixed on dev) | .520 [.440, .595] | −.020 [−.085, .040] | .185 | .194 | 1.0 |
| 1 | confidence threshold (logprob) | .545 [.465, .625] | +.005 [−.050, .060] | .163 | .130 | 1.68 |
| 1 | risk-aware (logistic regression) | .550 [.470, .625] | +.010 [−.025, .050] | .098 | .065 | 1.23 |
| 1 | oracle (upper bound) | .625 [.545, .700] | +.085 | .185 | 0 | 0.09 |
| 2 | always RETRY | .590 [.505, .675] | +.050 [−.035, .135] | .380 | .232 | 2.0 |
| 2 | best fixed on dev (REVERIFY) | .520 | −.020 | .185 | .194 | 1.0 |
| 2 | confidence threshold (logprob) → RETRY | .590 [.505, .670] | +.050 [−.030, .135] | .359 | .213 | 2.62 |
| 2 | **risk-aware (logistic regression)** | **.600 [.520, .680]** | **+.060 [.020, .100]** | .163 | **.028** | 1.45 |
| 2 | oracle | .750 [.670, .825] | +.210 | .457 | 0 | 0.34 |
| 3 | always REPLAN | .555 [.470, .640] | +.015 [−.060, .085] | .304 | .232 | 3.0 |
| 3 | risk-aware (logistic regression) | .595 [.510, .675] | +.055 [.015, .100] | .152 | .028 | 1.51 |
| 3 | oracle | .775 [.700, .850] | +.235 | .511 | 0 | 0.41 |

Random feasible action (exact expectation): .53 at B1, .55 at B2, .551 at B3.

**Findings:**
1. **Damage dominates naive recovery.** Every always-act policy damages about 19–23% of correct finals. Its net gain is ≈ 0, with CIs including 0.
2. **The risk-aware selective policy is the only one whose net-gain CI excludes 0** (B2: +.06 [.02, .10]; B3: +.055 [.015, .10]).
   - It acts on about 23% of states and keeps degradation at .028.
   - It recovers less (.16) than always-RETRY (.38).
   - Its advantage is avoiding damage, not finding more fixes.
3. **Large headroom remains.** The oracle reaches .75–.78. Logged single draws make the oracle optimistic.
4. **Overfitting risk of simple tuning.** The "best fixed action on dev" picked REVERIFY at B2/B3, which was worse than RETRY on eval. With 100 dev tasks, tuning on one draw per state is noisy.
5. **Context from B02/B03:** the zero-cost alternative of *not running the verifier at all* (V0, .655, one call fewer) beats every recovery policy here (.60 at best). That arm was not in the action set, because the controller acts after the B3 chain. **For this system, removing the harmful verifier is a larger gain than recovering after it.** This is an exploratory observation, and it motivates adding a REVERT-TO-CANDIDATE action in the follow-up (`docs/rl_followup_design.md`).

**Pareto frontier** (eval; extra calls including the signal): no recovery at 0 calls (.54) → random feasible at 1.0 (.55) → **risk-aware at 1.445 (.60)**. No policy outside the oracle exceeds .60.
