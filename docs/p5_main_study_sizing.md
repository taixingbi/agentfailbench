# P5 main-study sizing (preliminary; from development data only)

Date: 2026-12-02. Script: `scripts/p5_sizing.py` → `results/tables/p5/p5_sizing.json`.

**Inputs are measured pilot quantities.** Effect sizes are **assumed scenarios**, not pilot estimates. No pilot significance was used to choose hypotheses.

## 1. Method

- **Unit:** a paired branch (injected vs identity, same source, location and context). The outcome is `d = success(identity) − success(injected)`.
- **Estimand:** the **placebo-adjusted** net degradation `Δ = E[d_fault] − E[d_placebo]`. The placebo is the noise floor (§3 of `p5_pilot_results.md`).
- **Variance:**
  - `Var(d) ≈ p_disc − Δ²`, where `p_disc` is the discordance rate.
  - Clustering: `DE = 1 + (m − 1)ρ`, where m = applicable pairs per task = R × severities × applicability.
  - `SE = sqrt((p_f − Δ²)/n_eff + p_p/n_eff)`.
- **Test:** two-sided, α = .05, Holm across k = 3 tests. Sizing uses the worst case, α/3.
- **Target:** power .80. Solve for tasks T at R = 1, 3, 5 source repetitions per task.
- **Pilot inputs:**

| Estimand | Pairs | Discordance | Net | ICC |
|---|---:|---:|---:|---:|
| H1 F2 at L2 | 59 | .339 | .237 | .285 |
| H2 F2 at L1 full | 45 | .178 | .089 | .216 |
| H3 F1 at L1 restricted | 44 | .386 | .250 | .539 |
| F1 L1 full | 48 | .167 | −.042 | .286 |
| Placebo | 252 | .099 | .004 | .069 |

- **Applicability (pilot):** H1 .819, H2 .625, H3 .611.

**Scenarios** (Δ is placebo-adjusted):

| Scenario | Δ | ρ | Discordance |
|---|---:|---:|---|
| Conservative | .05 | .30 | max(pilot, placebo + Δ) × 1.25 |
| Expected | .10 | .15 | pilot |
| Optimistic | .15 | .05 | pilot |
| Expected, pilot ICC | .10 | each estimand's pilot ICC | pilot |

## 2. Tasks needed for 80% power (and power at the 200 available tasks)

R is the number of source repetitions per task. Each cell shows tasks needed (power at 200 tasks).

| Scenario | Estimand | R = 1 | R = 3 | R = 5 |
|---|---|---|---|---|
| Conservative | H1 | 1,662 (.10) | 1,012 (.17) | 882 (.20) |
| Conservative | H2 | 1,238 (.14) | 702 (.25) | 594 (.30) |
| Conservative | H3 | >2,000 (.08) | 1,244 (.14) | 1,050 (.16) |
| Expected | H1 | 300 (.60) | **146 (.92)** | 114 (.97) |
| Expected | H2 | 252 (.69) | **114 (.97)** | 88 (.99) |
| Expected | H3 | 422 (.44) | 192 (.82) | 144 (.92) |
| Expected, pilot ICC | H1 | 324 (.56) | **194 (.82)** | 168 (.88) |
| Expected, pilot ICC | H2 | 256 (.68) | **130 (.95)** | 104 (.98) |
| Expected, pilot ICC | H3 | 458 (.40) | 332 (.55) | 306 (.59) |
| Optimistic | H1 / H2 / H3 | 122 / 124 / 180 | 48 / 46 / 68 | 34 / 32 / 46 |

**Reading the table:**
- With 200 main-candidate tasks (100 GSM8K + 100 HotpotQA) and R = 3, the two F2 estimands reach ≥ .82 power if the true placebo-adjusted effect is about .10, even with the pilot's own clustering.
- **A .05 effect is not detectable with the available tasks at any R considered.** The conservative scenario is infeasible.
- **Restricted F1 (H3) is under-powered at its pilot ICC.** It is therefore proposed as a diagnostic secondary, not a primary hypothesis.

## 3. Proposed main-study size and resources

**Proposal:** all 200 fault-core tasks × R = 3 source repetitions; the v2 cell grid; branch counts at pilot applicability.

| R | Source runs (B3) | Branches | Model calls (sources + branches) | Input / output tokens | GPU wall clock | Trace storage |
|---|---:|---:|---:|---|---|---:|
| 1 | 200 | ≈3,361 | ≈5,922 | 5.9 M / 0.43 M | ≈23 min at pilot rate; ≈40 min at E0 rate | 0.08 GB |
| **3 (proposed)** | **600** | **≈10,083** | **≈17,767** | **17.7 M / 1.3 M** | **≈69 min at pilot rate (4.27 calls/s); ≈121 min at E0 rate (2.45 calls/s)** | **0.24 GB** |
| 5 | 1,000 | ≈16,806 | ≈29,611 | 29.5 M / 2.2 M | ≈116 min; ≈201 min | 0.39 GB |

**Assumptions behind the resource figures:**
- Per-call means are 995 input / 73 output tokens. Source runs (3 calls each) are longer than branch calls, so the E0 rate is the conservative figure.
- Storage counts traces only. The per-branch trace size is 22 KB.

## 4. What this sizing accounts for, and what it does not

**Accounted for:**
- repeated executions of the same task (design effect);
- applicability (pairs per task);
- domain composition (the pilot has equal GSM8K and HotpotQA counts, like the main candidate);
- multiplicity (Holm worst case, α/3);
- the placebo noise floor (variance of the placebo arm included).

**Not accounted for:**
1. **Invalid upstream states.** Clean-qualified conditional estimands lose about 30–40% of pairs (identity correct in .61–.71 of pilot pairs). Conditional analyses are secondary, and their power is lower.
2. **Indeterminate propagation labels.** Pilot coverage was .95. Propagation estimands are descriptive (proportions with CIs) and are not powered.
3. **Difficulty shift.** Main-candidate tasks may differ in difficulty from dev tasks, which changes discordance and applicability.
4. **ICC uncertainty.** Pilot ICCs come from ≤ 12 tasks and are very imprecise. The pilot-ICC scenario is a sensitivity analysis, not a prediction.
5. **Placebo variants pooled.** P0c alone has discordance .22. Sizing uses the pooled placebo.
