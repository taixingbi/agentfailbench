# P11-B09: Budget analysis

Evidence class: **P11** (descriptive). Generated from `results/tables/p11/p11_analysis.json`.

## Qwen: accuracy vs extra-call budget

| Budget (extra calls) | AMTV-sep accuracy | mean calls | max calls | mean tokens | escalation | AMTV-comb accuracy | mean calls | mean tokens |
|---|---|---:|---:|---:|---:|---|---:|---:|
| 0 | 0.700 [0.647, 0.750] (n=300) | 2.0 | 2 | 2254.0 | 0.0 | 0.727 [0.677, 0.773] (n=300) | 1.0 | 1033.7 |
| 1 | 0.700 [0.647, 0.750] (n=300) | 3.0 | 3 | 3287.7 | 0.0 | 0.727 [0.677, 0.773] (n=300) | 2.0 | 2067.0 |
| 2 | 0.747 [0.697, 0.793] (n=300) | 3.27 | 4 | 3585.9 | 0.0 | 0.750 [0.700, 0.797] (n=300) | 2.2 | 2271.1 |
| 3 | 0.733 [0.680, 0.783] (n=300) | 3.54 | 5 | 4013.0 | 0.27 | 0.727 [0.677, 0.777] (n=300) | 2.4 | 2578.2 |
| 4 | 0.743 [0.693, 0.793] (n=300) | 3.557 | 6 | 4033.2 | 0.27 | 0.733 [0.683, 0.780] (n=300) | 2.433 | 2620.2 |
| full | 0.743 [0.693, 0.793] (n=300) | 3.557 | 6 | 4033.2 | 0.27 | 0.733 [0.683, 0.780] (n=300) | 2.433 | 2620.2 |

| Self-consistency reference | accuracy | mean calls | mean tokens |
|---|---|---:|---:|
| B0_single | 0.727 [0.677, 0.773] (n=300) | 1.0 | 1033.7 |
| B2_fixed_SC_k3 | 0.750 [0.700, 0.797] (n=300) | 3.0 | 3105.6 |
| B2_fixed_SC_k5 | 0.747 [0.700, 0.793] (n=300) | 5.0 | 5177.7 |
| B3_ASC_kmax3 | 0.750 [0.700, 0.797] (n=300) | 2.2 | 2271.1 |
| B3_ASC_kmax4 | 0.757 [0.710, 0.803] (n=300) | 2.267 | 2340.4 |
| B3_ASC_kmax5 | 0.760 [0.713, 0.807] (n=300) | 2.3 | 2379.6 |

## Mistral: accuracy vs extra-call budget

| Budget (extra calls) | AMTV-sep accuracy | mean calls | max calls | mean tokens | escalation | AMTV-comb accuracy | mean calls | mean tokens |
|---|---|---:|---:|---:|---:|---|---:|---:|
| 0 | 0.370 [0.320, 0.427] (n=300) | 2.0 | 2 | 2621.4 | 0.0 | 0.387 [0.333, 0.443] (n=300) | 1.0 | 1161.9 |
| 1 | 0.370 [0.320, 0.427] (n=300) | 3.0 | 3 | 3783.3 | 0.0 | 0.387 [0.333, 0.443] (n=300) | 2.0 | 2320.7 |
| 2 | 0.430 [0.373, 0.487] (n=300) | 3.643 | 4 | 4472.4 | 0.0 | 0.430 [0.373, 0.487] (n=300) | 2.553 | 2870.6 |
| 3 | 0.417 [0.367, 0.473] (n=300) | 4.287 | 5 | 5568.4 | 0.6433 | 0.397 [0.343, 0.450] (n=300) | 3.107 | 3772.2 |
| 4 | 0.430 [0.377, 0.487] (n=300) | 4.643 | 6 | 5955.5 | 0.6433 | 0.423 [0.370, 0.480] (n=300) | 3.433 | 4082.9 |
| full | 0.430 [0.377, 0.487] (n=300) | 4.643 | 6 | 5955.5 | 0.6433 | 0.423 [0.370, 0.480] (n=300) | 3.433 | 4082.9 |

| Self-consistency reference | accuracy | mean calls | mean tokens |
|---|---|---:|---:|
| B0_single | 0.387 [0.333, 0.443] (n=300) | 1.0 | 1161.9 |
| B2_fixed_SC_k3 | 0.433 [0.377, 0.490] (n=300) | 3.0 | 3486.0 |
| B2_fixed_SC_k5 | 0.470 [0.413, 0.527] (n=300) | 5.0 | 5799.5 |
| B3_ASC_kmax3 | 0.433 [0.377, 0.490] (n=300) | 2.553 | 2870.6 |
| B3_ASC_kmax4 | 0.453 [0.397, 0.510] (n=300) | 2.913 | 3219.1 |
| B3_ASC_kmax5 | 0.480 [0.423, 0.537] (n=300) | 3.16 | 3446.3 |

## Reading

- The frozen strong verifiers cost 2 calls per comparison (both orders). With budgets ≤ 2, AMTV-sep can afford only the resample and the third sample, so it never escalates.
- A budget of ≥ 3 adds the strong-verifier tier. Compare budget 2 (resample plus third sample, i.e. B6) with budget ≥ 3 for the marginal value of strong verification. The paired estimate is in `p11_matched_budget_comparison.md` ("value of the strong-verifier tier").
- Self-consistency over single-agent samples reaches its accuracy at lower cost than any AMTV-sep configuration, because the sep architecture pays 2 calls for its base candidate.

