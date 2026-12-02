# P8-B06: placebo robustness and measurement reliability (EXPLORATORY)

**Source of numbers:** `results/tables/p8/p8_analysis.json` → `b06`.

P7 data are re-analysed with the frozen functions and labelled **EXPLORATORY (P7 data)**. P8 adds the line-break placebo P0d on separate tasks.

## 1. Identity replay vs placebo replay (P7 data; 200 tasks, 600 sources)

| Branch (vs matched identity) | Correctness flip rate [95% CI] | Signed change (placebo − identity) |
|---|---|---|
| P0a, L1 (executor receives) | .130 [.100, .162] | +.013 [−.013, .043] |
| P0b, L1 | .175 [.142, .208] | −.002 [−.033, .030] |
| P0c, L1 | .142 [.110, .175] | +.008 [−.020, .037] |
| P0a, L1 restricted | .118 [.090, .148] | +.012 [−.015, .038] |
| P0a, L2 (verifier receives) | .107 [.082, .133] | +.013 [−.013, .038] |
| P0b, L2 | .133 [.107, .162] | +.003 [−.028, .033] |
| P0c, L2 | .125 [.098, .152] | +.005 [−.022, .032] |

**Seed-matched identity replay vs the source run** (success agreement):
- L1 full: **.985** [.973, .995].
- L2: **.997** [.992, 1.0].
- L1 restricted: .775. This changes the executor's context, so it is not a replay.

**Reading:**
- Replaying the same message with the same seed almost reproduces the outcome.
- Any meaning-preserving perturbation re-samples it: 11–18% of outcomes flip, with **no net direction** (all signed changes have CIs including 0).
- Sensitivity is slightly higher when the executor receives the perturbation (L1: .13–.18) than when the verifier does (L2: .11–.13).
- Variance across the three variants is modest; P0b (trailing space) is the most disruptive at L1.

## 2. New transformation P0d (line breaks), P8 tasks

| Branch (vs identity) | Applicable | Flip rate | Signed change | Answer text change |
|---|---:|---|---|---|
| P0a, L1 | 400 | .128 [.093, .163] | +.018 [−.018, .050] | .218 |
| P0d, L1 | **43** | .163 [.044, .310] | −.070 [−.227, .085] | .209 |
| P0a, L2 | 400 | .103 [.073, .133] | −.013 [−.043, .018] | .198 |
| P0d, L2 | 304 | .082 [.053, .113] | −.003 [−.033, .027] | .197 |

P8 identity replay success agreement: .988 (L1), .995 (L2).

- **Applicability:** P0d applies only where an eligible string contains internal sentence punctuation. At L1 that is just 43/400 plans, so P0d at L1 is too sparse to interpret.
- **Pooling:** P0d passes the same validity check (whitespace-collapse equality, hash change). It is reported separately and **not pooled** with P0a–c.
- **Equivalent JSON serialization is not applicable.** Agents receive canonical JSON, so key order and indentation never reach the model. It was not run.

## 3. Does the placebo correction change the P7 conclusions? (P7 data, frozen functions)

| Reference arm | H1 (L2) estimate [95% CI] | H2 (L1) estimate [95% CI] |
|---|---|---|
| Identity | .150 [.103, .199] | .067 [.020, .114] |
| P0a | .162 [.113, .211] | .072 [.028, .116] |
| P0b | .156 [.105, .204] | .063 [.018, .107] |
| P0c | .152 [.109, .199] | .074 [.029, .121] |
| **P0a+b+c (frozen primary)** | **.157 [.111, .200]** | **.070 [.031, .110]** |

These secondary runs use B = 2,000 / 20,000 permutations, so the primary row differs from the frozen output in the third decimal of the CI.

**No conclusion changes.** All references give positive effects with CIs excluding 0 at both locations.

**Methodological implication:**
- Placebo replay matters for **interpreting variability**. About 13% of outcomes churn under meaning-preserving perturbation, against about 1.5% under identity replay. Identity-replay noise therefore understates perturbation noise roughly ten-fold.
- In this system the churn is symmetric, so it does **not bias** fault-effect estimates.
- A placebo reference is therefore a robustness check that passed here. We do not claim it is a correction that changed results.
