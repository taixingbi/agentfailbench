# P7 confirmatory main study `main-study-v1`: results

Date: 2026-12-02 (UTC).

**Source of every number:** `results/tables/p7/p7_confirmatory.json`. That file is the output of the frozen plan (`configs/analysis/main_study_v1_analysis_plan.json`, run by the frozen `experiments/confirmatory.py`), applied to records extracted by the frozen `scripts/p5_analysis.py` (`results/tables/p7/records/p5_analysis.json`). No analysis code or plan was changed after the freeze.

**Scope of the claims:**
- The system is Qwen2.5-7B-Instruct in a homogeneous planner→executor→verifier chain, with v1 prompts and frozen sampling.
- Domains: GSM8K and HotpotQA-distractor.
- 200 tasks × 3 source runs.
- The study makes no claims about other models, prompts, topologies or domains.

## 1. Execution

| | Value |
|---|---|
| Source runs | 600/600, 1,800 calls (server_reported 1,800/1,800), 1.88 M input / 0.18 M output tokens. Invalid output 0.06% |
| Branches | 12,000 planned; **10,019 executable** (4,019 injected, 6,000 controls); 7,820 invalid candidate mutations rejected before execution; **10,019/10,019 executed** |
| Branch calls | **15,877**; dry-run prediction 15,878. 15.05 M input / 1.13 M output tokens |
| Terminations | 9,977 completed, 22 invalid output, 20 rejected. **0 unscored** |
| P7 total | **17,677 calls** (ceiling 21,000); 16.93 M / 1.31 M tokens; GPU wall clock 13.4 min (sources) + 61.0 min (branches) |
| Traffic | Source session Δ 1,800 = own calls (55 samples). Branch session Δ 15,877 = own calls (244 samples). Both no-op resume sessions Δ 0. **0 unexplained requests** |

## 2. Primary hypotheses (Holm over {H1, H2}, family α = .05)

The estimand is the task-level mean of (placebo-arm success − F2 success). Test: two-sided sign-flip test with 100,000 draws; CI: task bootstrap with B = 10,000.

| | Estimate [95% CI] | Tasks / pairs | p | Holm p | Supported |
|---|---|---:|---:|---:|---|
| **H1** F2 at executor→verifier (L2) | **.157 [.112, .202]** | 182 / 847 | 1.0e-5 | 2.0e-5 | **Yes** |
| **H2** F2 at planner→executor (L1, full context) | **.070 [.031, .109]** | 164 / 794 | 6.6e-4 | 6.6e-4 | **Yes** |

p = 1.0e-5 is the Monte Carlo floor (1/100,001).

**Reported separately (never subtracted):**

| | identity − fault | identity − placebo |
|---|---|---|
| H1 (L2) | .150 [.102, .198] | −.007 [−.031, .016] |
| H2 (L1) | .067 [.022, .113] | −.007 [−.031, .018] |

**Pre-specified sensitivity analyses (S4):**

| | H1 | H2 |
|---|---|---|
| S1 only | .158 [.107, .212] | .068 [.024, .112] |
| S2 only | .193 [.132, .255] | .115 [.057, .174] |
| P0a-only reference | .162 [.112, .212] | .072 [.029, .115] |
| Clean-qualified sources (identity correct) | .306 [.240, .372] (133 tasks) | .176 [.114, .240] (124 tasks) |
| Unscored-as-success bound | identical (0 unscored) | identical |
| GSM8K / HotpotQA (point estimates) | .259 / .032 | .113 / .018 |

**Reading:**
- Factual corruption of an inter-agent message lowers chain success relative to a meaning-preserving perturbation of the same message, at both handoffs.
- The effect is about **twice as large at the executor→verifier handoff as at the planner→executor handoff**. This is descriptive: the location contrast itself was not a pre-registered test.
- The effect is concentrated in GSM8K. HotpotQA point estimates are small. Per-domain CIs are not part of the frozen output and are not claimed.

## 3. Key secondary S1: F1 × executor context (own α = .05)

| Quantity | Estimate [95% CI] | Tasks | p |
|---|---|---:|---:|
| Injection-induced degradation, full context (C00 − C01) | −.023 [−.065, .019] | 163 | .29 |
| Injection-induced degradation, restricted context (C10 − C11) | .248 [.180, .315] | 154 | 1e-5 |
| **Interaction** (restricted − full), identity reference | **.266 [.193, .341]** | 154 | 1e-5 |
| Interaction, P0a reference | .264 [.192, .337] | 154 | 1e-5 |
| Interaction, solvable sources only | .276 [.199, .353] | 146 | 1e-5 |
| **Restriction-induced degradation, clean** (C00 − C10) | **.000 [−.038, .040]** | 200 | 1.0 |

**Reading:**
- Deleting required plan facts has **no detectable effect when the executor also sees the full task**: a null, with the CI excluding effects beyond .065.
- The same deletion lowers success by .25 when the executor sees only the question.
- Restricting context by itself had no measurable cost on clean runs.
- This is consistent with **redundancy-based re-derivation** masking information loss in realistic full-context chains. It is a sensitivity difference between two systems, not evidence that the restricted system is a better measurement (preregistration §6).

## 4. Descriptive secondaries

- **S2, F1 at L1 full vs placebo:** −.018 [−.057, .019]. Null.
- **S3, F1 at L2 vs placebo:** .094 [.055, .135], 194 tasks. Deleting the candidate's derivation lowers verified success.

**Propagation taxonomy v2** (coverage = share not indeterminate; an absence of observed propagation is not evidence of no propagation):

| Cell | n | Reproduced | Transformed | Correct recovery | Recovery attempted, wrong | Verifier-induced | Unrelated | No observable | Indeterminate | Coverage |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F2 L2 (H1) | 847 | 448 | 10 | 127 | 140 | 29 | 20 | 54 | 19 | .978 |
| F2 L1 (H2) | 794 | 411 | 29 | 210 | 90 | 10 | 4 | 16 | 24 | .970 |

**Verifier transitions** (candidate → final; verifier-induced degradation = C→I among correct candidates):

| Cell | C→C | C→I | I→C | I→I | VID rate | Decisions (accept / revise / reject / none) |
|---|---:|---:|---:|---:|---:|---|
| Identity L2 | 299 | 88 | 21 | 192 | **.227** | 275 / 323 / 1 / 1 |
| Placebo L2 (a/b/c) | 901 | 260 | 72 | 567 | .224 | 794 / 998 / 0 / 8 |
| F2 L2 | 148 | 130 | 191 | 378 | .468 | 147 / 696 / 4 / 0 |
| Identity L1 | 299 | 87 | 18 | 196 | .225 | 277 / 322 / 0 / 1 |
| F2 L1 | 299 | 87 | 95 | 313 | .225 | 244 / 548 / 0 / 2 |

- The rewriting verifier turns **about 22–23% of correct clean candidates into wrong final answers** (identity branches).
- It repairs far fewer wrong candidates (I→C 21 of 213 at identity L2).
- **F2 at L2, split by severity** (descriptive, from the frozen records):
  - **S1** (answer intact, one reasoning or intermediate value corrupted): C→C 148, **C→I 130**, I→C 24, I→I 118. The verifier rewrites **130/278 (.468) correct candidate answers to wrong ones** when their supporting reasoning is corrupted, about twice its clean rate (.227).
  - **S2** (the answer itself corrupted, so every candidate is wrong by construction): I→C 167, I→I 260. The verifier **repairs 167/427 (.39)**.
  - **Conclusion:** a corrupted message raises both verifier repair and verifier-induced damage; damage dominates when the answer was right. B01 (P8) analyses this further, labelled exploratory.

**Placebo noise profile** (all variants pooled):
- Correctness changes in .133 [.115, .151] of placebo branches vs the matched identity branch (556/4,190).
- The answer key changes in 1,137/4,190.
- Clean-vs-placebo net success is ≈ 0 for both primaries.
- **Interpretation:** the placebo re-samples outcomes symmetrically. It does not bias success, but it widens the noise against which semantic effects must be distinguished.

## 5. Null, negative and limiting findings

- F1 under full context: null at L1 (S1 full and S2).
- HotpotQA: small F2 effects (point estimates .03 at L2, .02 at L1).
- Clean − placebo: null for both locations. So the primary (placebo-referenced) and identity-referenced fault effects agree closely here (.157 vs .150; .070 vs .067). In this study the placebo reference changed the precision interpretation, not the conclusion.
- The verifier is net-harmful on clean candidates (as in E0).
- The location difference (H1 vs H2) and the domain differences are descriptive only.
