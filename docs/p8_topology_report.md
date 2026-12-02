# P8-B03: agent topology comparison (EXPLORATORY)

- **Setup:** the same model, sampling and v1 prompts throughout (strong single: `single_strong_p8x`). P8 split, R = 2 runs per task.
- **Arm sources:** T1 and T3 come from the P8 B3 runs: T1 is the executor candidate before verification, and T3 is the verified final. The other arms are independent runs.
- **Source of numbers:** `results/tables/p8/p8_analysis.json` → `b03`.

| Arm | Calls | Eval accuracy [95% CI] | GSM8K / HotpotQA | Mean tokens | Mean latency (ms, sequential) |
|---|---:|---|---|---:|---:|
| T0 single | 1 | **.725 [.645, .805]** | .81 / .64 | 1,026 | 3,684 |
| T0-SC3 single, self-consistency | 3 | **.750 [.670, .825]** | .86 / .64 | 3,083 | 10,926 |
| T0+ strong single (plan-solve-check) | 1 | .650 [.565, .735] | .66 / .64 | 1,086 | 3,668 |
| T1 planner + executor | 2 | .655 [.575, .735] | .71 / .60 | — | — |
| T2 single + independent verifier | 2 | .595 [.505, .675] | .67 / .52 | 2,195 | 5,352 |
| T3 planner + executor + verifier | 3 | .540 [.460, .620] | .52 / .56 | 3,376 | 10,643 |

**Paired task-level differences on eval** (100 tasks):

| Comparison | Difference [95% CI] |
|---|---|
| T3 − SC3 (3 calls each) | **−.210 [−.285, −.145]** |
| T1 − T2 (2 calls each) | +.060 [−.020, .140] |
| T3 − T1 (adding the verifier) | −.115 [−.185, −.050] |
| T2 − T0 (adding a verifier to a single agent) | −.130 [−.185, −.075] |
| T1 − T0 (separating planning from execution) | −.070 [−.125, −.015] |
| T0+ − T0 (strong vs plain single prompt) | −.075 [−.130, −.020] |
| T3 − T0+ | −.110 [−.185, −.035] |

Dev plus eval (200 tasks) gives the same signs. The CI for T1 − T2 includes 0 in both.

**Answers to the B03 questions (this model, these tasks):**

1. **Does separating planning and execution help?** No: T1 is .07 below T0. Any degradation from the plan handoff is not offset by a benefit from planning.
2. **Does intermediate communication add failure opportunities?** It is consistent with that. Every added handoff lowered accuracy, and P7 shows that corrupted handoffs propagate. Natural-error propagation through handoffs was not directly isolated here.
3. **Does independent verification help?** No. Adding the rewriting verifier lowered accuracy both for a single agent (−.13) and for the two-agent chain (−.115).
4. **Do two-agent workflows offer a better accuracy–cost trade-off?** No. At 2 calls, neither two-agent arm beats a 1-call single agent. At 3 calls, self-consistency beats the 3-agent chain by .21.
5. **A strong single prompt that plans and checks itself** also underperforms the plain single prompt (−.075). Self-checking in one response did not help either.

**Limits:**
- One 7B model, two domains and one prompt family.
- The multi-role prompts were qualified for format, not optimised for accuracy (E0/P3), so the result may not hold with prompts tuned per topology.
- No claim of general inferiority or superiority of any topology.
