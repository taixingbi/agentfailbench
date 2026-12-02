# Gate G8 report: P8 exploratory research

Date: 2026-12-02 (UTC). **Decision: G8 PASS.**

The criteria were fixed in `docs/p8_plan.md` §4 before execution. G8 assesses integrity, reproducibility and completeness. It does not assess method performance, and several P8 results are negative.

| # | Criterion | Evidence | Status |
|---|---|---|---|
| G8.1 | Plan fixed before the first P8 model call | `docs/p8_plan.md` committed in `e933331` at ≈02:39 UTC. First P8 call 03:43:14 UTC | PASS |
| G8.2 | Split disjoint and outcome-independent | `p8_split.json`: eligible minus pilot and main IDs, seeded; assertion in `p8_build_split.py`; byte-reproducible | PASS |
| G8.3 | Namespaces complete and clean; ceiling respected | p8_b3 800/800, p8_topology 1,200/1,200, p8_strong_single 400/400 (audits ok, 0 unscored); p8_branches 2,747/2,747 (0 unscored, 0 trace-hash mismatches); signals 1,200/1,200. All 5 sessions traffic-clean (Δ = own calls). **P8 calls 10,390 ≤ 15,000** | PASS |
| G8.4 | No oracle information in features | Features are only `obs_*` (18). The assertion in `p8_ml.py` rejects label, outcome, reference, ID and fault names. 0 label hits in 2,747 branch contexts | PASS |
| G8.5 | Policies and thresholds fixed on dev before eval scoring | `p8_analysis.py` tunes τ, δ and actions on `split == dev` only. The ML is trained on dev, with out-of-fold predictions for tuning | PASS |
| G8.6 | Reproducible | Records, ML and analysis outputs are byte-identical on rerun | PASS |
| G8.7 | P7 data labelled; P7 outputs unchanged | All P7-derived keys carry `EXPLORATORY_P7_data`. `results/tables/p7/p7_checksums.sha256` verifies | PASS |
| G8.8 | Regression and lint | `make test` and `make lint` at commit | PASS |
| G8.9 | Reports | Verifier reliability (B01+B02), topology, recovery, risk prediction, placebo robustness, integrated analysis + contribution assessment | PASS |

**Deviations and limitations:**
1. The GPU driver's step log recorded the signals step as 0 calls; it parsed the wrong JSON object. The real calls (1,200) are confirmed by the signals traffic session. The ceiling was never at risk (10,390 total).
2. XGBoost was unavailable (missing `libomp`); sklearn histogram gradient boosting was used instead.
3. P0d at L1 was applicable to only 43/400 plans.
4. T1 is the B3 executor candidate (not an independent B2 run), as planned.
5. The analysis was corrected once before reporting: the P7 identity-replay agreement had pooled restricted-context identity branches. It is now split by location and context (`p8_analysis.py`).

**Local tag:** `p8-g8-pass`. Not pushed.
