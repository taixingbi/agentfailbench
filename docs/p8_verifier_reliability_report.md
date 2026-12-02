# P8-B01/B02: verifier failure mechanisms and alternative verifier architectures (EXPLORATORY)

**Sources:**
- `results/tables/p8/p8_analysis.json` (keys `b01`, `b02`);
- `results/tables/p8/p8_records.json` (400 states = P8 B3 reps 0–1 on 200 P8 tasks; 100 dev / 100 eval tasks).

P7 data are re-analysed descriptively and are labelled as such. CIs are 95% task-cluster bootstraps. **Everything in this report is exploratory.**

## B01: failure mechanisms

**P8 natural states** (all 400; the rewriting verifier on clean executor candidates):

| | All | GSM8K | HotpotQA |
|---|---|---|---|
| Transitions C→C / C→I / I→C / I→I | 209 / 61 / 20 / 110 | 109 / 44 / 9 / 38 | 100 / 17 / 11 / 72 |
| Verifier-induced degradation P(final wrong \| candidate correct) | **.226 [.173, .281]** | .288 [.207, .373] | .145 [.086, .210] |
| Repair P(final correct \| candidate wrong) | .154 [.092, .227] | .191 [.087, .313] | .133 [.060, .219] |
| False acceptance (wrong among accepted) | .274 [.204, .350] | .127 [.063, .203] | .361 [.262, .469] |
| Miss rate (accepted among wrong) = **detection failure** | .446 [.347, .541] | .213 [.111, .327] | .578 [.446, .706] |
| Unnecessary revision (flagged among correct) | .430 [.365, .498] | .549 [.463, .629] | .274 [.183, .374] |
| **Correction failure** (still wrong among flagged wrong) | .722 [.609, .824] | .757 [.588, .895] | .686 [.514, .838] |

**Reading:**
- In GSM8K the verifier detects most wrong candidates (miss .21), but it also flags more than half of the correct ones and rarely produces a correct revision. Its failure there is mainly **correction failure plus over-revision**.
- In HotpotQA it misses most wrong candidates (miss .58). Its failure there is mainly **detection failure**.

**Do observable signals predict harmful verification?** Among correct candidates (61 harmed vs 209 not), AUROC for C→I:
- "verifier changed the answer": .983. This is near-tautological, since damage requires a change. It does show that *reverting* changes avoids almost all damage, at the cost of the repairs.
- logprob P(correct) of the candidate or the final: .713.
- verifier rationale length: .580.
- detection-only confidence: .568.
- candidate length / executor tokens: ≈ .47–.52.

**P7 F2 branches whose identity branch was correct (EXPLORATORY, P7 data):**

| | L2 | L1 |
|---|---:|---:|
| Branches | 488 | 461 |
| Final wrong | 220 | 150 |
| …with a reproduced or transformed fault signature (propagation) | 171 | 110 |
| …verifier-induced, no signature | 15 | 4 |
| …recovery attempted but still wrong | 32 | 27 |
| …indeterminate | 2 | 9 |

- Most fault-induced failures carry the injected value downstream (propagation).
- Amplification beyond propagation (verifier-induced failure without a signature) is uncommon: 15 and 4.
- The P7 F2-L2-S1 cell shows the verifier rewrites .468 of correct answers when their reasoning is corrupted, against .227 on clean branches (`docs/p7_results.md` §4).

## B02: verifier architectures on the same frozen candidates

Threshold for V4 (selective revision): τ = .907 on logprob P(candidate correct), chosen on dev. Scored on eval (100 tasks, 200 states):

| Arm | Accuracy | Recovery I→C | Harmful C→I | Calls | Tokens |
|---|---|---|---|---:|---:|
| V0 no verifier (executor candidate) | **.655 [.575, .735]** | — | — | 2 | 2,230 |
| V1 rewriting verifier (E0/P7 contract) | .540 [.460, .620] | .145 [.060, .242] | **.252 [.174, .341]** | 3 | 3,376 |
| V2 detection-only (answer unchanged) | .655 | — | — | 3 | 3,269 |
| V3 continuous score (answer unchanged) | .655 | — | — | 3 | 3,119 |
| V4 selective revision (V1 output only if P(correct) < τ) | .620 [.535, .705] | .072 [.015, .141] | .092 [.039, .153] | 3.24 | 3,390 |

On dev, V4 was .705 vs V0 .695. **On eval, the dev advantage did not hold.**

**Detection** (wrong candidate = positive; eval):

| Signal | AUROC | False acceptance | False rejection | Miss |
|---|---:|---|---|---|
| V1 flag (revise or reject) | .557 | .293 | .604 | .420 |
| V2 detection-only confidence (prompted) | .558 | .312 | .467 | .768 |
| V3 logprob P(correct), Youden τ from dev | .637 | .230 | .566 | .290 |

**Calibration** (eval; Brier / 10-bin ECE):

| Score | Brier | ECE |
|---|---:|---:|
| Logprob P(candidate correct) | .340 | .345 |
| Prompted confidence | .323 | .321 |
| Logprob P(final correct) | .371 | .373 |

Both kinds of score are over-confident and poorly calibrated. Prompted confidence and probability-based scores are reported separately. The probability-based score is a first-token Yes/No expectation in the spirit of LLM-as-a-Verifier; **no novelty is claimed for it**.

**Conclusions (exploratory, this model and prompt set):**
- The rewriting verifier lowers accuracy by about 11.5 points relative to using no verifier, at the cost of one extra call. Its damage to correct answers (.25) outweighs its repairs (.15 of wrong ones).
- Detection-only and continuous-score verifiers avoid the damage, but they cannot repair. Their detection is weak (AUROC ≤ .64), so as gatekeepers they would mostly trade coverage for little accuracy.
- Selective revision reduces damage (.09) but does not beat the no-verifier arm on eval.
