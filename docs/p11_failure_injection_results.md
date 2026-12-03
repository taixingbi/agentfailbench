# P11-B07: System-level failure injection on the AMTV reference architecture

Evidence class: **P11.** L1/L2 use the frozen protocol-v2 operators (P5–P7 compatible) on the P11 chains. Generated from `results/tables/p11/p11_analysis.json` (`injection`).

**Fault locations:**
- **L1:** planner → executor message.
- **L2:** executor → downstream message. The candidate A′ that AMTV consumes is the delivered (mutated) copy.
- **L3:** strong-verifier input only. A mutated copy of A goes to the strong verifier, and the preserved A remains the selectable answer.
- **L4:** control-plane **simulation**. The strong verifier's resolved decision is flipped. This is an artificial control fault and is **not** presented as a semantic model failure.
- **L5:** not applicable. The controller's final selection has no message edge.

**Pools:** AMTV replays use the faulted A′ with the clean independent resamples S1/S2. The resampler never sees A′.

**Labels:** labels (kind, severity) are used only to group results. The controller sees only answer keys and message views.

## Mistral: per-condition outcomes (p11_eval)

| Condition | n | A′ correct | B4 success | AMTV success | B4 recovery given A′ wrong | AMTV recovery given A′ wrong | B4 harm given A′ correct | AMTV harm given A′ correct | AMTV escalates given A′ wrong | escalation |
|---|---:|---|---|---|---|---|---|---|---|---|
| L1/F1/S1 | 149 | 0.336 [0.262, 0.409] (n=149) | 0.262 [0.195, 0.336] (n=149) | 0.443 [0.362, 0.523] (n=149) | 0.101 [0.040, 0.162] (n=99) | 0.222 [0.141, 0.303] (n=99) | 0.420 [0.280, 0.560] (n=50) | 0.120 [0.040, 0.200] (n=50) | 0.869 [0.798, 0.929] (n=99) | 0.732 [0.658, 0.799] (n=149) |
| L1/F2/S1 | 226 | 0.257 [0.203, 0.314] (n=226) | 0.173 [0.124, 0.226] (n=226) | 0.416 [0.350, 0.478] (n=226) | 0.030 [0.006, 0.059] (n=168) | 0.244 [0.179, 0.309] (n=168) | 0.414 [0.293, 0.534] (n=58) | 0.086 [0.017, 0.155] (n=58) | 0.887 [0.839, 0.934] (n=168) | 0.726 [0.668, 0.783] (n=226) |
| L1/F2/S2 | 142 | 0.204 [0.141, 0.275] (n=142) | 0.176 [0.120, 0.239] (n=142) | 0.401 [0.317, 0.479] (n=142) | 0.071 [0.026, 0.124] (n=113) | 0.257 [0.177, 0.336] (n=113) | 0.414 [0.241, 0.586] (n=29) | 0.035 [0.000, 0.103] (n=29) | 0.920 [0.867, 0.965] (n=113) | 0.775 [0.704, 0.845] (n=142) |
| L1/P0/S0 | 298 | 0.393 [0.339, 0.450] (n=298) | 0.305 [0.252, 0.359] (n=298) | 0.443 [0.386, 0.500] (n=298) | 0.050 [0.022, 0.083] (n=181) | 0.155 [0.105, 0.210] (n=181) | 0.299 [0.222, 0.376] (n=117) | 0.111 [0.060, 0.171] (n=117) | 0.796 [0.735, 0.851] (n=181) | 0.631 [0.577, 0.685] (n=298) |
| L1/identity/S0 | 298 | 0.376 [0.322, 0.429] (n=298) | 0.285 [0.235, 0.336] (n=298) | 0.436 [0.379, 0.493] (n=298) | 0.065 [0.032, 0.102] (n=186) | 0.167 [0.113, 0.226] (n=186) | 0.348 [0.259, 0.438] (n=112) | 0.116 [0.062, 0.179] (n=112) | 0.801 [0.742, 0.860] (n=186) | 0.638 [0.581, 0.691] (n=298) |
| L2/F2/S1 | 207 | 0.391 [0.329, 0.454] (n=207) | 0.208 [0.155, 0.261] (n=207) | 0.469 [0.396, 0.536] (n=207) | 0.040 [0.008, 0.071] (n=126) | 0.206 [0.135, 0.278] (n=126) | 0.531 [0.432, 0.642] (n=81) | 0.123 [0.062, 0.198] (n=81) | 0.841 [0.778, 0.897] (n=126) | 0.667 [0.604, 0.730] (n=207) |
| L2/F2/S2 | 203 | 0.000 [0.000, 0.000] (n=203) | 0.099 [0.059, 0.143] (n=203) | 0.296 [0.236, 0.360] (n=203) | 0.099 [0.059, 0.143] (n=203) | 0.296 [0.236, 0.360] (n=203) | — | — | 0.980 [0.961, 0.995] (n=203) | 0.980 [0.961, 0.995] (n=203) |
| L2/P0/S0 | 298 | 0.372 [0.319, 0.429] (n=298) | 0.265 [0.215, 0.319] (n=298) | 0.436 [0.379, 0.493] (n=298) | 0.064 [0.032, 0.102] (n=187) | 0.150 [0.102, 0.203] (n=187) | 0.396 [0.306, 0.486] (n=111) | 0.081 [0.036, 0.135] (n=111) | 0.807 [0.749, 0.861] (n=187) | 0.641 [0.584, 0.695] (n=298) |
| L2/identity/S0 | 298 | 0.372 [0.319, 0.429] (n=298) | 0.289 [0.238, 0.342] (n=298) | 0.433 [0.379, 0.490] (n=298) | 0.053 [0.021, 0.091] (n=187) | 0.166 [0.112, 0.219] (n=187) | 0.315 [0.234, 0.396] (n=111) | 0.117 [0.063, 0.180] (n=111) | 0.807 [0.749, 0.861] (n=187) | 0.641 [0.584, 0.695] (n=298) |

**Placebo-controlled F2 effects** (task-paired: P0 placebo − F2, i.e. the success drop attributable to the semantic fault):

| Location | B4 | AMTV |
|---|---|---|
| L1 | 0.132 [0.073, 0.198] (n=227) | 0.075 [0.024, 0.123] (n=227) |
| L2 | 0.128 [0.078, 0.176] (n=255) | 0.088 [0.053, 0.123] (n=255) |

Pooled difference-in-differences (B4 drop − AMTV drop): 0.053 [0.002, 0.108] (n=263).

**L3: mutated copy shown only to the strong verifier** (clean escalating states, A vs S1 disagree; single SV decision, unresolved → A):

| Cell | n | success faulted | success clean (same tasks) | faulted − clean | selects resample, faulted | selects resample, clean |
|---|---:|---|---|---|---|---|
| L3/F2/S1 | 138 | 0.326 [0.246, 0.406] (n=138) | 0.312 [0.232, 0.391] (n=138) | 0.015 [-0.029, 0.058] (n=138) | 0.399 [0.312, 0.485] (n=138) | 0.290 [0.217, 0.370] (n=138) |
| L3/F2/S2 | 133 | 0.286 [0.210, 0.361] (n=133) | 0.316 [0.241, 0.399] (n=133) | -0.030 [-0.075, 0.015] (n=133) | 0.353 [0.278, 0.436] (n=133) | 0.286 [0.210, 0.361] (n=133) |
| L3/P0/S0 | 191 | 0.278 [0.215, 0.340] (n=191) | 0.283 [0.220, 0.345] (n=191) | -0.005 [-0.037, 0.026] (n=191) | 0.278 [0.215, 0.340] (n=191) | 0.304 [0.236, 0.366] (n=191) |

**L4 control-plane SIMULATION** (flip each resolved strong-verifier decision; n = 86 resolved escalations): success 0.337 [0.244, 0.442] (n=86) clean vs 0.116 [0.058, 0.186] (n=86) flipped. This bounds the damage a corrupted decision channel could do. It is not a model failure.

## Qwen: per-condition outcomes (p11_eval)

| Condition | n | A′ correct | B4 success | AMTV success | B4 recovery given A′ wrong | AMTV recovery given A′ wrong | B4 harm given A′ correct | AMTV harm given A′ correct | AMTV escalates given A′ wrong | escalation |
|---|---:|---|---|---|---|---|---|---|---|---|
| L1/F1/S1 | 190 | 0.721 [0.653, 0.784] (n=190) | 0.626 [0.558, 0.695] (n=190) | 0.774 [0.711, 0.832] (n=190) | 0.057 [0.000, 0.132] (n=53) | 0.283 [0.170, 0.415] (n=53) | 0.153 [0.095, 0.219] (n=137) | 0.036 [0.007, 0.073] (n=137) | 0.736 [0.623, 0.849] (n=53) | 0.263 [0.200, 0.326] (n=190) |
| L1/F2/S1 | 234 | 0.551 [0.487, 0.615] (n=234) | 0.568 [0.504, 0.628] (n=234) | 0.752 [0.697, 0.808] (n=234) | 0.248 [0.162, 0.333] (n=105) | 0.486 [0.391, 0.581] (n=105) | 0.171 [0.108, 0.233] (n=129) | 0.031 [0.008, 0.062] (n=129) | 0.829 [0.752, 0.895] (n=105) | 0.414 [0.350, 0.474] (n=234) |
| L1/F2/S2 | 158 | 0.462 [0.386, 0.538] (n=158) | 0.500 [0.424, 0.576] (n=158) | 0.785 [0.722, 0.842] (n=158) | 0.188 [0.106, 0.271] (n=85) | 0.635 [0.529, 0.741] (n=85) | 0.137 [0.069, 0.219] (n=73) | 0.041 [0.000, 0.096] (n=73) | 0.929 [0.871, 0.977] (n=85) | 0.538 [0.462, 0.614] (n=158) |
| L1/P0/S0 | 300 | 0.687 [0.633, 0.740] (n=300) | 0.563 [0.507, 0.623] (n=300) | 0.743 [0.693, 0.790] (n=300) | 0.043 [0.011, 0.085] (n=94) | 0.255 [0.170, 0.351] (n=94) | 0.199 [0.146, 0.257] (n=206) | 0.034 [0.010, 0.063] (n=206) | 0.649 [0.553, 0.745] (n=94) | 0.267 [0.220, 0.317] (n=300) |
| L1/identity/S0 | 300 | 0.700 [0.647, 0.750] (n=300) | 0.610 [0.557, 0.667] (n=300) | 0.740 [0.690, 0.790] (n=300) | 0.078 [0.022, 0.133] (n=90) | 0.244 [0.156, 0.333] (n=90) | 0.162 [0.114, 0.214] (n=210) | 0.048 [0.024, 0.081] (n=210) | 0.678 [0.578, 0.778] (n=90) | 0.270 [0.220, 0.320] (n=300) |
| L2/F2/S1 | 210 | 0.724 [0.662, 0.781] (n=210) | 0.429 [0.362, 0.495] (n=210) | 0.757 [0.700, 0.814] (n=210) | 0.069 [0.017, 0.138] (n=58) | 0.293 [0.190, 0.414] (n=58) | 0.434 [0.355, 0.513] (n=152) | 0.066 [0.026, 0.112] (n=152) | 0.741 [0.621, 0.845] (n=58) | 0.271 [0.209, 0.333] (n=210) |
| L2/F2/S2 | 215 | 0.000 [0.000, 0.000] (n=215) | 0.386 [0.321, 0.456] (n=215) | 0.688 [0.623, 0.749] (n=215) | 0.386 [0.321, 0.456] (n=215) | 0.688 [0.623, 0.749] (n=215) | — | — | 0.995 [0.986, 1.000] (n=215) | 0.995 [0.986, 1.000] (n=215) |
| L2/P0/S0 | 300 | 0.700 [0.647, 0.750] (n=300) | 0.583 [0.530, 0.637] (n=300) | 0.747 [0.693, 0.797] (n=300) | 0.044 [0.011, 0.089] (n=90) | 0.256 [0.167, 0.344] (n=90) | 0.186 [0.138, 0.238] (n=210) | 0.043 [0.019, 0.071] (n=210) | 0.678 [0.578, 0.778] (n=90) | 0.270 [0.220, 0.320] (n=300) |
| L2/identity/S0 | 300 | 0.700 [0.647, 0.750] (n=300) | 0.613 [0.560, 0.670] (n=300) | 0.743 [0.693, 0.793] (n=300) | 0.078 [0.022, 0.133] (n=90) | 0.256 [0.167, 0.344] (n=90) | 0.157 [0.110, 0.209] (n=210) | 0.048 [0.024, 0.081] (n=210) | 0.678 [0.578, 0.778] (n=90) | 0.270 [0.220, 0.320] (n=300) |

**Placebo-controlled F2 effects** (task-paired: P0 placebo − F2, i.e. the success drop attributable to the semantic fault):

| Location | B4 | AMTV |
|---|---|---|
| L1 | 0.047 [-0.009, 0.102] (n=235) | 0.013 [-0.015, 0.040] (n=235) |
| L2 | 0.180 [0.121, 0.236] (n=261) | 0.065 [0.035, 0.096] (n=261) |

Pooled difference-in-differences (B4 drop − AMTV drop): 0.080 [0.033, 0.129] (n=265).

**L3: mutated copy shown only to the strong verifier** (clean escalating states, A vs S1 disagree; single SV decision, unresolved → A):

| Cell | n | success faulted | success clean (same tasks) | faulted − clean | selects resample, faulted | selects resample, clean |
|---|---:|---|---|---|---|---|
| L3/F2/S1 | 57 | 0.351 [0.228, 0.474] (n=57) | 0.368 [0.246, 0.491] (n=57) | -0.018 [-0.105, 0.070] (n=57) | 0.789 [0.684, 0.895] (n=57) | 0.579 [0.456, 0.702] (n=57) |
| L3/F2/S2 | 52 | 0.442 [0.308, 0.577] (n=52) | 0.442 [0.308, 0.577] (n=52) | 0.000 [-0.096, 0.096] (n=52) | 0.692 [0.577, 0.808] (n=52) | 0.615 [0.481, 0.731] (n=52) |
| L3/P0/S0 | 81 | 0.395 [0.296, 0.506] (n=81) | 0.370 [0.272, 0.481] (n=81) | 0.025 [0.000, 0.062] (n=81) | 0.617 [0.506, 0.728] (n=81) | 0.617 [0.506, 0.716] (n=81) |

**L4 control-plane SIMULATION** (flip each resolved strong-verifier decision; n = 76 resolved escalations): success 0.395 [0.276, 0.500] (n=76) clean vs 0.197 [0.105, 0.289] (n=76) flipped. This bounds the damage a corrupted decision channel could do. It is not a model failure.

## Notes

- L2/F2/S2 mutates the answer field itself (S2 severity). A′ is therefore wrong **by construction**, and the cell measures pure recovery.
- Not-applicable branches (no valid target, structural) are excluded per cell with recorded reasons (`injection_manifest.json`).
- Mistral uses the D-067 structural subset (298 tasks).
- A′ is a mutated **copy**. The preserved source candidate and source traces are unchanged (immutable messages and new hashes; the audit verifies this).

