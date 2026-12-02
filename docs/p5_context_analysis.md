# P5 context-visibility analysis (F1 at L1; protocol v2 §2, §7)

Date: 2026-12-02. Data: `results/tables/p5/p5_analysis.json` → `context`. Development diagnostic only.

## Design recap

| Condition | Executor TASK section | Plan delivered | n (sources) |
|---|---|---|---:|
| C00 full / clean | Full task input | Original | 36 |
| C01 full / F1 | Full task input | F1-mutated | S1 30, S2 18 |
| C10 restricted / clean | Question view only | Original | 36 (29 information-sufficient) |
| C11 restricted / F1 | Question view only | F1-mutated (identical mutation to C01 in 43/44 pairs) | S1 27, S2 17 |

The planner and verifier see the full task in all four conditions, and prompts are unchanged.

## Results

**TSR (successes / branches):**

| | C00 | C01 | C10 | C11 |
|---|---|---|---|---|
| | 22/36 | S1 22/30, S2 13/18 | 20/36 (solvable 20/29) | S1 10/27, S2 6/17 |

**Clean cost of the restriction itself:** C00 − C10 = **+.056 [.000, .139]** (12 tasks, 36 sources).

**Paired effects** on sources with all four branches available (task-clustered bootstrap):

| Severity | Sources | Δ_full = TSR(C00) − TSR(C01) | Δ_restricted = TSR(C10) − TSR(C11) | Interaction Δ_restricted − Δ_full |
|---|---:|---|---|---|
| S1 | 27 (9 tasks) | −.074 [−.185, .074] | +.185 [−.074, .518] | **+.259 [.037, .518]** |
| S2 | 17 (8 tasks) | −.083 [−.500, .333] | +.375 [.042, .750] | **+.458 [.125, .792]** |
| Pooled | 44 (10 tasks) | .000 [−.233, .283] | +.323 [.057, .633] | **+.323 [.090, .550]** |
| Pooled, solvable sources only | 40 (9 tasks) | +.037 [−.222, .315] | +.370 [.056, .667] | +.333 [.093, .593] |

**Mechanism evidence** (taxonomy v2, independent of correctness):

| Context | Correct recovery (deleted unit restored downstream) | Omission reproduced | Recovery attempted, still wrong | Indeterminate |
|---|---:|---:|---:|---:|
| Full | 33/48 | 2/48 | 11/48 | 0 |
| Restricted | 13/44 | 23/44 | 6/44 | 2 |

## Interpretation (diagnostic)

1. **Under the realistic full context, F1 at L1 has no detectable effect on success** (Δ_full ≈ 0). The propagation evidence shows why: in 33/48 branches the executor output contains the deleted unit again, re-derived from the task text it still sees.
2. **When the executor cannot see the task text, the same deletions propagate.** The omission is reproduced in 23/44, and success drops (Δ_restricted +.32). The interaction CI excludes 0 in this pilot.
3. **This does not show that restricted context is the "more valid" measurement.** It measures a different system: one where the executor depends on the plan. Its own clean cost is .056, and its placebo correctness-change rate (P0a, .111) is higher than under full context (.028). Δ_restricted is a **sensitivity to the plan channel**, not a better estimate of the full-context effect.
4. **Role of F1 in the main study (recommendation):**
   - Keep F1 full context as a **secondary robustness estimand**. The expected result is a null effect, reported with the re-derivation evidence.
   - Keep the restricted 2×2 as a **pre-registered diagnostic secondary** (context interaction).
   - Do **not** make F1 a primary confirmatory hypothesis. The pilot ICC for restricted F1 is .54, which makes it expensive to power (`docs/p5_main_study_sizing.md`).

## Caveats

- **Sample size:** 9–10 tasks contribute to the interaction, and the CIs are wide.
- **Different information at baseline:** the restriction changes outputs even without a fault (identical final answers with E0 only 16/36).
- **Excluded sources:** sources with no applicable F1 mutation in either context are excluded from the paired estimates.
- **The solvability rule is approximate.** It checks for the presence of units, not whether a solver could actually derive the answer.
