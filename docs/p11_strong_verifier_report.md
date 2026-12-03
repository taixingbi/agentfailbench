# P11-B04: Strong-verifier qualification (dev only) and frozen choices

Evidence class: **P11.** Generated from `results/tables/p11/frozen_thresholds.json`, which is written once per model by `scripts/p11_analysis.py --stage freeze` (D-066). The rules follow `docs/p11_protocol.md` §5 and §7.

**Setup:**
- Each strong verifier (SV1 discrete selection, SV2 score-token expectation, SV3 four-criterion scores) is a **non-rewriting** pairwise judge. It only selects between two existing candidates, or abstains.
- Every pair is judged in both orders. SV1 and SV3 must agree across orders; otherwise the result is *unresolved*.
- Pairs are formed only where the light rule would escalate (keys differ): sep = (A, S1) and comb = (S1, S2).
- Accuracy is measured on pairs where exactly one candidate is correct ("one-correct"). An unresolved result falls back to the first candidate (A), exactly as the controller does.

## Frozen choices

| Model | frozen at (UTC) | frozen variant | dev one-correct accuracy SV1 / SV2 / SV3 | light rule (always A), same pairs | qualified over light rule | τ (SV2) | ASC k_max | AMTV-sep dev mean calls |
|---|---|---|---|---:|---|---:|---:|---:|
| mistral | 2026-12-03T00:29:33Z | **SV1** | 0.625 / 0.438 / 0.616 | 0.438 | True | 0.0 | 5 | 4.84 |
| qwen | 2026-12-03T00:22:02Z | **SV3** | 0.639 / 0.639 / 0.656 | 0.443 | True | 0.0 | 5 | 3.67 |

File hash: `sha256:0ea8096337fe12bfeea3800efa238bac67d2db484660823198e54cc84d098702`.

## Mistral: dev qualification per pair type and variant

| pair/variant | pairs | one-correct | accuracy (unresolved → A) | accuracy (unresolved = wrong) | light rule | harmful selection (picks the wrong one) | resolved rate | order consistency (SV1) | position bias: P(first) for SV1, mean score bias for SV2/SV3 | pairwise ranking accuracy (SV2/SV3) | mean calls | mean tokens |
|---|---:|---:|---|---|---|---|---|---|---:|---|---:|---:|
| comb/SV1 | 120 | 51 | 0.627 [0.490, 0.765] (n=51) | 0.333 [0.216, 0.471] (n=51) | 0.490 [0.353, 0.627] (n=51) | 0.078 [0.020, 0.157] (n=51) | 0.408 [0.317, 0.500] (n=120) | 0.450 [0.358, 0.542] (n=120) | 0.613 | — | 2.0 | 2797.4 |
| comb/SV2 | 120 | 51 | 0.490 [0.353, 0.627] (n=51) | 0.000 [0.000, 0.000] (n=51) | 0.490 [0.353, 0.627] (n=51) | 0.000 [0.000, 0.000] (n=51) | 0.000 [0.000, 0.000] (n=120) | — | 0.000 | — | 4.0 | 4825.4 |
| comb/SV3 | 120 | 51 | 0.569 [0.431, 0.706] (n=51) | 0.490 [0.353, 0.627] (n=51) | 0.490 [0.353, 0.627] (n=51) | 0.353 [0.216, 0.490] (n=51) | 0.808 [0.733, 0.875] (n=120) | — | 1.458 | 0.581 [0.442, 0.744] (n=43) | 2.0 | 2862.7 |
| sep/SV1 | 143 | 61 | 0.623 [0.508, 0.738] (n=61) | 0.377 [0.262, 0.492] (n=61) | 0.393 [0.279, 0.525] (n=61) | 0.115 [0.033, 0.197] (n=61) | 0.427 [0.343, 0.503] (n=143) | 0.455 [0.371, 0.531] (n=143) | 0.549 | — | 2.0 | 2766.0 |
| sep/SV2 | 143 | 61 | 0.393 [0.279, 0.525] (n=61) | 0.000 [0.000, 0.000] (n=61) | 0.393 [0.279, 0.525] (n=61) | 0.000 [0.000, 0.000] (n=61) | 0.000 [0.000, 0.000] (n=143) | — | 0.000 | — | 4.0 | 4799.2 |
| sep/SV3 | 143 | 61 | 0.656 [0.541, 0.770] (n=61) | 0.656 [0.541, 0.770] (n=61) | 0.393 [0.279, 0.525] (n=61) | 0.328 [0.213, 0.443] (n=61) | 0.888 [0.832, 0.937] (n=143) | — | 1.741 | 0.667 [0.550, 0.783] (n=60) | 2.0 | 2849.6 |

## Qwen: dev qualification per pair type and variant

| pair/variant | pairs | one-correct | accuracy (unresolved → A) | accuracy (unresolved = wrong) | light rule | harmful selection (picks the wrong one) | resolved rate | order consistency (SV1) | position bias: P(first) for SV1, mean score bias for SV2/SV3 | pairwise ranking accuracy (SV2/SV3) | mean calls | mean tokens |
|---|---:|---:|---|---|---|---|---|---|---:|---|---:|---:|
| comb/SV1 | 41 | 25 | 0.600 [0.400, 0.800] (n=25) | 0.400 [0.200, 0.600] (n=25) | 0.560 [0.360, 0.760] (n=25) | 0.120 [0.000, 0.280] (n=25) | 0.537 [0.390, 0.683] (n=41) | 0.561 [0.415, 0.707] (n=41) | 0.622 | — | 2.0 | 2833.2 |
| comb/SV2 | 41 | 25 | 0.640 [0.440, 0.840] (n=25) | 0.640 [0.440, 0.840] (n=25) | 0.560 [0.360, 0.760] (n=25) | 0.360 [0.160, 0.560] (n=25) | 1.000 [1.000, 1.000] (n=41) | — | 2.418 | 0.640 [0.440, 0.840] (n=25) | 4.0 | 5115.3 |
| ↳ comb/SV2 calibration | | | Brier 0.403, ECE 0.405; min digit mass (median) 1.000 | | | | | | | | | |
| comb/SV3 | 41 | 25 | 0.640 [0.440, 0.800] (n=25) | 0.640 [0.440, 0.800] (n=25) | 0.560 [0.360, 0.760] (n=25) | 0.200 [0.040, 0.360] (n=25) | 0.902 [0.805, 0.976] (n=41) | — | 2.061 | 0.762 [0.571, 0.905] (n=21) | 2.0 | 2924.5 |
| sep/SV1 | 62 | 36 | 0.667 [0.500, 0.806] (n=36) | 0.528 [0.361, 0.694] (n=36) | 0.361 [0.194, 0.528] (n=36) | 0.139 [0.028, 0.278] (n=36) | 0.661 [0.532, 0.774] (n=62) | 0.661 [0.532, 0.774] (n=62) | 0.532 | — | 2.0 | 2794.0 |
| sep/SV2 | 62 | 36 | 0.639 [0.472, 0.806] (n=36) | 0.639 [0.472, 0.806] (n=36) | 0.361 [0.194, 0.528] (n=36) | 0.361 [0.194, 0.528] (n=36) | 1.000 [1.000, 1.000] (n=62) | — | 1.701 | 0.639 [0.472, 0.806] (n=36) | 4.0 | 5034.5 |
| ↳ sep/SV2 calibration | | | Brier 0.407, ECE 0.410; min digit mass (median) 1.000 | | | | | | | | | |
| sep/SV3 | 62 | 36 | 0.667 [0.500, 0.806] (n=36) | 0.639 [0.472, 0.806] (n=36) | 0.361 [0.194, 0.528] (n=36) | 0.306 [0.167, 0.472] (n=36) | 0.887 [0.806, 0.968] (n=62) | — | 1.226 | 0.676 [0.529, 0.824] (n=34) | 2.0 | 2883.3 |

## Reading

- The frozen variant is chosen by a pre-registered rule: best pooled dev one-correct accuracy, with ties going to fewer calls. "Qualified over light rule" means only that the point estimate beats always keeping A on the same pairs. **The dev samples are small** (tens of one-correct pairs per cell), and several CIs overlap the light rule. Qualification is therefore weak evidence, and B08 tests the effect on held-out eval tasks.
- **Position bias:** P(first position chosen) above 0.5 shows a first-position preference in single orders. Counterbalancing turns order-inconsistent judgements into *unresolved* results, which is why resolved rates are well below 1.
- **Harmful selection** is the rate at which the strong verifier picks the wrong candidate when exactly one is correct. It is non-zero for every variant. Because the verifier never rewrites, the worst case is selecting an existing wrong candidate.
- **SV2 is non-functional on Mistral under the frozen request design.** With `max_tokens = 1`, Mistral-7B-Instruct-v0.3 emits a bare space token first (SentencePiece word boundary), not a digit. Digit mass is therefore about 0, and all 620 Mistral SV2 judgements (dev and eval) are *unresolved*. This is a tokenizer/serving interaction, not a judgement about candidate quality. It was **not** patched after the fact, because that would redefine a frozen verifier after seeing results. The frozen selection rule excluded SV2 for Mistral on accuracy anyway. A follow-up should allow a leading whitespace token, or read the logprobs at the first digit position.
- **SV2 (logprob score expectation):** τ was frozen only if SV2 won. Otherwise τ is not applicable, and the SV2 numbers are reported as descriptive replication of the LLM-as-a-Verifier scoring idea [FT: 2607.05391] at 7B scale, granularity 9, K = 1, a single criterion.

