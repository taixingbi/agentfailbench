# P10-B07: RL feasibility assessment (decision; no training)

**Inputs:**
- B05: `docs/p10_recovery_signal_feasibility.md`;
- B06: `docs/p10_selective_recovery_report.md`;
- P8-B04/B05.

**Training data:** only P8 and P10 dev tasks were used for any fitting. P7 confirmatory tasks were never used.

| Decision question | Evidence | Answer |
|---|---|---|
| Do observable signals predict **which** candidate is correct? | Only agreement with a **same-model independent resample** (AUROC .85–.87 among one-correct disagreements). Logprob scores, detection-only confidence, verifier rationale features and a weaker model's answers: near chance or harmful | **Partially.** One signal family works, and it costs one extra call |
| Do additional recovery **actions** improve outcomes net of damage? | Always-RETRY −.085, always-REPLAN −.100, REVERIFY −.045 (P10 eval). P8: naive actions ≈ 0 net. Damage of actions is not predictable (P8 AUROC ≈ .5) | **No**, not as generated actions. Value comes from **selecting among existing answers** |
| Does the improvement justify the inference cost? | Best policy +.060 [.020, .100] at +2 calls vs no verifier. The single-agent baseline with a resample (B1) gives +.025 (n.s.). The plain single agent (1 call, .665 on p10_eval) is about as accurate as the 2-call no-verifier chain (.640) | **Modest.** A cost-aware deployment would compare against self-consistency of a single agent at equal calls (not run in the pilot) |
| Is there sequential structure beyond single-step selection? | Every gain is captured by one-shot selection after a fixed set of calls. Multi-step actions (retry → reverify) were never better than their one-step components. Observations do not change in ways that make later decisions informative | **No evidence** of a genuine sequential problem |

## Recommendation

1. **Do not start sequential RL** (DQN / PPO / offline RL). The evidence describes a **single-step answer-selection problem with a cost on gathering evidence**, not a sequential control problem.
2. If pursued, use **supervised selection / a contextual bandit**:
   - context = executor answer + cheap signals;
   - arms = {stop with the executor answer; buy a same-model resample, then select; buy a verifier pass, then select};
   - reward = correctness − λ·calls, with the damage-to-correct penalty explicit.
   - The decision of interest is **whether to buy the resample at all**, given cheap signals. A **constrained contextual bandit** (cost budget plus a chance constraint on damage) is the appropriate formulation.
3. **Required before any learning claim:**
   - a self-consistency baseline at matched calls;
   - ≥ 3 resamples per state, to learn when a second resample is worth it;
   - logged propensities under a randomized exploration policy (P6 §12 schema);
   - an independent test split.
4. **Cross-model escalation is only worth testing with a stronger second model.** With Mistral-7B as the second model, every cross-model action was harmful.
