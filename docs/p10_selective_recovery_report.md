# P10-B06: selective-recovery pilot (EXPLORATORY)

**Main question (pre-specified):** can selective recovery outperform **simply removing the verifier** under comparable inference budgets?

**Setup:**
- **States:** 400 Qwen B3 v1 states (`p10_qwen_b3` reps 0–1). 200 are on `p10_dev` (fitting) and 200 on `p10_eval` (scoring, once). The P10 split is disjoint from P7, P8 and pilot tasks.
- **Logged per state:**
  - REVERIFY and RETRY_EXECUTOR (fresh seeds);
  - REPLAN (independent B3);
  - Qwen independent resample (`p10_single` / `p10_single_dev`);
  - Mistral independent solve and Mistral verifier;
  - logprob scores.
- **Pilot calls:** 4,800 (≤ 5,000). Data collected 8:25–8:33 AM and 10:03–10:11 AM ET.
- **Budgets:** extra calls counted relative to the 2-call planner + executor system, including the verifier call made before any rollback.
- **Policies:** fitted on dev only. Ground truth is never a policy input.
- **Source of numbers:** `results/tables/p10/p10_analysis.json` → `b06`.

## 1. Results (eval; no verifier = .640 [.555, .725])

| Budget | Policy | Success [95% CI] | vs no verifier [95% CI] | Damage P(✗ \| exec ✓) | Repair P(✓ \| exec ✗) |
|---|---|---|---|---:|---:|
| 0 | **No verifier (KEEP_EXECUTOR)** | **.640** | 0 | 0 | 0 |
| 1 | Always accept verifier | .545 | **−.095 [−.145, −.045]** | .203 | .097 |
| 1 | REVERT_TO_EXECUTOR (always) | .640 | 0 (same answer as B0, +1 call) | 0 | 0 |
| 1 | Random executor / verifier | .593 | −.048 [−.073, −.023] | — | — |
| 1 | Learned select executor vs verifier | .640 | 0 (always picked the executor) | 0 | 0 |
| 1 | Qwen independent resample only | .665 | +.025 [−.040, .085] | .125 | .292 |
| 1 | Mistral verifier / Mistral independent | .285 / .340 | −.355 / −.300 | .570 / .531 | .028 / .111 |
| 2 | Pick the answer the Qwen resample supports | .660 | **+.020 [.005, .040]** | 0 | .056 |
| 2 | Pick the answer the Mistral solve supports | .630 | −.010 [−.030, .010] | .023 | .014 |
| 2 | **Learned select {executor, verifier, Qwen resample}** (chosen on dev) | **.700 [.615, .785]** | **+.060 [.020, .100]** | .031 | .222 |
| 2 | REVERIFY (second verifier draw if the first changed the answer) | .595 | −.045 [−.075, −.015] | .102 | .056 |
| 2 | Always RETRY_EXECUTOR | .555 | −.085 [−.155, −.020] | .242 | .194 |
| 3 | Learned select + Mistral (chosen on dev) | .700 | +.060 [.020, .100] | .031 | .222 |
| 3 | Confidence select (logprob; verifier + 2 scores) | .605 | −.035 [−.065, −.005] | .070 | .028 |
| 3 | Majority {executor, verifier, resample, retry} | .655 | +.015 [−.005, .040] | .008 | .056 |
| 3 | Always REPLAN | .540 | −.100 [−.165, −.035] | .242 | .153 |

**Oracle upper bounds:**

| Budget | Oracle | Success |
|---|---|---:|
| B1 | {executor, verifier} | .675 |
| B2 | {+ resample} | .760 |
| B3 | {+ Mistral} | .770 |

**Post-hoc ablation** (added after the eval results were seen; excluded from best-policy selection):

| Ablation | Success | vs no verifier |
|---|---:|---|
| Learned select executor vs Qwen resample, **no verifier** (B1) | .675 | +.035 [−.025, .090] |

## 2. Answer to the main question

- **Yes, at budget 2.** Selective answer selection over {executor, verifier, same-model resample} beats removing the verifier by **+6.0 points [2.0, 10.0]**, while damaging only 3.1% of correct executor answers.
- **The verifier is not the main source of the gain.**
  - Selecting between executor and resample without any verifier gives +.035 (CI includes 0).
  - Adding the verifier as a third option raises this to +.060.
  - Most of the benefit comes from an **independent same-model resample**, i.e. self-consistency-like evidence.
- **At budget 1, no policy beats removing the verifier.** The learned executor-vs-verifier selector learns to *always keep the executor*.
- **Every "act-always" recovery action is harmful:** RETRY, REPLAN and REVERIFY all lose 4.5–10 points.
- **Cross-model (Mistral) signals and actions are harmful or useless** with this weaker model.
- **Gap to the oracle:** the oracle at B2 (.760) leaves .06 of headroom over the best learned policy.
