# P6 power sensitivity and resource review (P6-B04)

Date: 2026-12-02. Script: `scripts/p6_power.py` → `results/tables/p6/p6_power.json` (byte-reproducible).

**Inputs:**
- Development pilot v2 records: 12 `prompt_dev` tasks, R = 3, the same grid as the main design.
- E0 B3 token metrics.

**The effect sizes δ ∈ {.05, .10, .15, .20} are assumed.** No pilot estimate is treated as a prediction. `scripts/p5_sizing.py` and `docs/p5_main_study_sizing.md` are preserved unchanged.

## 1. Why the P5 sizing is replaced

The P5 figure (power ≈ .82 at Δ = .10 for H1 under the pilot ICC) is **not exact**, and it does not match the frozen estimand:

1. **Estimand.** P5 sized an identity-referenced difference minus a separately estimated placebo discordance term, treating the two arms as independent. The frozen primary (preregistration §5) is a **direct paired** contrast: placebo-arm success − fault success within the same source.
2. **Clustering model.** P5 used a design effect `1 + (m − 1)ρ` with ICCs estimated from ≤ 12 tasks. It also used a pair-level Bernoulli variance approximation.
3. **Multiplicity.** P5 sized for Holm over k = 3 (α/3). The frozen family is k = 2 (α/2).

The P6 method works at the **analysis unit itself**:
- D_t = the task mean of (placebo-arm − fault) pairs, at R = 3 as in the main design.
- Power = Φ(δ√n / σ_T − z_{1−α′/2}) for the task-level test.
- Clustering by repetition and severity, pair-level correlation and the number of applicable pairs per task are all inside σ_T. They need no separate ICC.

## 2. What is accounted for

| Requirement (authorization §9) | How |
|---|---|
| Task-level clustering | σ_T is the SD of task means at R = 3 (the analysis unit) |
| Operator applicability | Task-level applicability from the pilot: H1 .917, H2 .750, S1 .833 → expected 183, 150 and 167 analysable tasks of 200. Pairs per task (H1 5.4, H2 5.0) are inside σ_T |
| Domain composition | Pooled σ_T, plus a stratified σ for a fixed 100/100 split with per-domain applicability (H1: GSM8K 1.00 / HotpotQA .83). The two agree within .015 for H1 and H2 |
| Multiple primary hypotheses | α′ = .025 (Holm worst case, k = 2) and α′ = .05 (Holm second step) |
| Missing or indeterminate measurements | Task loss of 0, 5 and 10%. Indeterminate propagation labels do not affect the primary outcome |
| Uncertainty in pilot variance | σ_T at the pilot point; one-sided 80% and 95% χ² upper bounds (df = tasks − 1); task-bootstrap 90th percentile; ×1.25 for a difficulty shift |

## 3. Results (n = expected analysable tasks; α′ = .025 unless stated)

**Pilot task-level SDs** (development only; the pilot effects are *not* inputs):

| Estimand | Tasks | σ_T (point) | 80% UCB | 95% UCB | Boot p90 | ×1.25 | Stratified |
|---|---:|---:|---:|---:|---:|---:|---:|
| H1 F2 L2 vs placebo | 11 | .304 | .386 | .485 | .357 | .380 | .306 |
| H2 F2 L1 full vs placebo | 9 | .269 | .354 | .460 | .297 | .336 | .284 |
| S1 F1 context interaction | 10 | .381 | .493 | .628 | .450 | .477 | .329 |

**Power at n = 183 (H1), 150 (H2), 167 (S1):**

| Estimand | σ scenario | δ = .05 | .10 | .15 | .20 |
|---|---|---:|---:|---:|---:|
| H1 | point | .49 | .99 | 1.00 | 1.00 |
| H1 | 80% UCB | .31 | .90 | 1.00 | 1.00 |
| H1 | 95% UCB | .20 | .71 | .97 | 1.00 |
| H2 | point | .52 | .99 | 1.00 | 1.00 |
| H2 | 80% UCB | .31 | .89 | 1.00 | 1.00 |
| H2 | 95% UCB | .18 | .66 | .96 | 1.00 |
| S1 (own α .05 shown in json; α′ .025 here) | point | .29 | .87 | 1.00 | 1.00 |
| S1 | 95% UCB | .11 | .43 | .80 | .97 |

**Minimum detectable effect** (80% power, α′ = .025):

| Estimand | Point σ, no loss | 95% UCB σ, 10% task loss |
|---|---:|---:|
| H1 | .069 | .116 |
| H2 | .068 | .122 |
| S1 | .091 | .158 |

**Conclusions:**
- **Δ = .05 is not reliably detectable** for any estimand under any σ scenario: power ≤ .52.
- A Δ of **.10** is detected with power ≥ .89 if σ_T is no worse than its 80% upper bound, and with ≥ .66 at the 95% bound.
- **Δ ≥ .15** is detected with power ≥ .96 for both primaries.
- **Minimum detectable effect under the final assumptions:** ≈ .07 (pilot σ) to ≈ .12 (pessimistic σ, 10% task loss).
- The key secondary S1 is adequately powered only for δ ≳ .10–.16. It remains secondary.

**Caveats:**
- σ_T comes from 9–11 tasks. The χ² bounds assume approximately normal task means, so they are approximate for bounded, discrete data.
- σ_T includes the pilot's own effect heterogeneity. Under a smaller true effect it may be somewhat smaller, so the point-σ results are not conservative in every respect.
- Main-candidate tasks may differ in difficulty from the dev tasks. This is the ×1.25 scenario.

## 4. Resource reconciliation (no double counting)

**Accounting rule:**
- A **source run** is a clean B3 chain (planner, executor, verifier = 3 calls). It is counted once.
- An **identity branch** is a separate re-execution of the downstream agents from a frozen source trace: 2 calls at L1, 1 at L2. It is counted as a branch.
- No call appears in both.

| Component | Count | Calls | Input tokens | Output tokens | Basis |
|---|---:|---:|---:|---:|---|
| Source runs | 600 | ≤ 1,800 | 1.84 M | 0.17 M | E0 B3 per-run means per domain (server_reported) |
| Branches, nominal | 12,000 (20 / source) | ≤ 19,200 (32 / source) | — | — | Grid × calls per location |
| Branches, expected | ≈ 10,083 | ≈ 15,967 | 15.88 M | 1.17 M | P5 per-cell executed counts and server_reported tokens × 600/36 |
| **Total expected** | — | **≈ 17,767** | **17.73 M** | **1.34 M** | — |
| Hard ceiling | — | **21,000** | — | ≤ 16.1 M (max_tokens 768) | Nominal grid |

**Reconciliation with P5 / the authorization:**
- "≈ 10,100 branches" = 10,083 expected executable branches (not the 12,000 nominal).
- "≈ 17,800 calls including source runs" = 1,800 + 15,967 = 17,767.
- "≈ 17.7 M input tokens" = 17.73 M. P5 applied the branch per-call mean to source calls as well; the P6 split by component gives the same total within 0.1 M.

**GPU wall clock** (measured rates, concurrency 8):

| Phase | Time |
|---|---|
| Sources at the E0 rate (2.45 calls/s) | 12.2 min |
| Branches at the P5 rate (4.27 calls/s) | 62.4 min |
| Branches at the E0 rate | 108.6 min |
| **Total** | **≈ 75–121 min** (the authorization's "70–121 min" lower bound assumed the branch rate for source calls too) |

**Storage:** ≈ 0.24 GB of traces.

**Stop thresholds** (preregistration §10):
- **Plan time:** dry-run branch calls > 19,959 (1.25 × expected), or a total above the 21,000 ceiling.
- **Run time:** recorded calls exceed the dry-run prediction.
- **Superseded rule:** P5's "+25% of expected calls" put the threshold at 22,208, above the hard ceiling, so it could never trigger. It is replaced.
