# P10-B04: strengthened prompts, 2 × 2, and prompt robustness of verifier harm (EXPLORATORY)

**Model:** Qwen (gpu-node-1).

**Source of numbers:** `results/tables/p10/p10_analysis.json` → `b04`, built from `results/tables/p10/p10_prompt_records.json`. CIs are task-cluster bootstraps.

## 1. Development and freeze (p10_prompt_dev: 40 tasks, R = 1; 600 calls; 7:40–8:05 AM ET)

| Dev arm | Accuracy | No-verifier accuracy | Verifier effect | C→I | I→C |
|---|---:|---:|---:|---:|---:|
| Original v1 | .600 | .700 | −.100 | .214 | .167 |
| V-s1 (strengthened verifier, rev 1) | .550 | .700 | −.150 | .250 | .083 |
| PE-s1 (strengthened planner/executor) | .600 | .750 | −.150 | .233 | .100 |
| BOTH-s1 | .525 | .750 | −.225 | .300 | .000 |
| **V-s2** (rev 2: restate the exact question; revise only with quoted evidence) | .675 | .700 | −.025 | .143 | .250 |
| **BOTH-s2** (PE-s1 + V-s2) | .675 | .750 | −.075 | .133 | .100 |

**Rev 1 failed to reduce harm.** Inspecting the dev C→I cases (dev tasks only) showed the verifier misreading the question and inventing errors. Rev 2 targeted that.

**Frozen before any eval run (D-059):**

| Arm | Prompt set |
|---|---|
| V | `v1-p10v-s2` |
| PE | `v1-p10pe-s1` |
| BOTH | `v1-p10both-s2` |

## 2. Evaluation (p10_eval: 100 tasks, R = 2, seed-matched; 8:07–8:26 AM ET)

| Arm | Final accuracy | No-verifier accuracy | Verifier effect [95% CI] | C→I \| C | I→C \| I | Decisions (accept / revise) |
|---|---|---:|---|---:|---:|---|
| Original | .545 [.465, .625] | .640 | **−.095 [−.145, −.045]** | .203 | .097 | 102 / 96 (+2 reject) |
| PE (strengthened planner/executor) | .585 | .660 | **−.075 [−.120, −.030]** | .136 | .044 | 119 / 81 |
| **V (strengthened verifier)** | **.630 [.545, .715]** | .640 | **−.010 [−.060, .040]** | **.102** | .153 | 130 / 69 |
| BOTH | .600 | .675 | **−.075 [−.130, −.020]** | .163 | .108 | 139 / 61 |
| Single agent (v1) | **.665 [.580, .745]** | — | — | — | — | — |
| Strong single (plan-solve-check) | .615 [.530, .695] | — | — | — | — | — |

**Paired differences vs Original** (eval, task-level):

| Arm | Difference [95% CI] |
|---|---|
| V | **+.085 [.020, .145]** |
| BOTH | +.055 [−.015, .125] |
| PE | +.040 [−.035, .110] |
| Single | **+.120 [.040, .190]** |
| Strong single | +.070 [.000, .140] |

## 3. Answers

- **Does harmful verification persist after improving prompt quality?**
  - **Partly, no.** A strengthened verifier halves the harmful-revision rate (.203 → .102) and brings the verifier's net effect to ≈ 0 (−.010 [−.060, .040]). It does **not** make the verifier net-beneficial.
  - With strengthened planner/executor prompts, the verifier still costs .075 (PE and BOTH arms; CIs exclude 0).
- **Is the original verifier's harm prompt-specific?** Largely yes. Its magnitude depends strongly on the verifier prompt. The P7/P8 verifier results should be read as properties of the v1 verifier prompt, not of verification in general.
- **Baselines:**
  - No multi-agent arm beats the plain single agent (.665). The best, V at .630, is 3.5 points lower, with overlapping CIs.
  - The strong single prompt again underperforms the plain single prompt.
- **Caveats:**
  - Strengthened prompts were developed on 40 dev tasks with 2 revisions, and the eval set is 100 tasks.
  - This is exploratory evidence for one model.
