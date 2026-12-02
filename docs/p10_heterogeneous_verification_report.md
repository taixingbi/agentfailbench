# P10-B03: heterogeneous verification, and independent solving vs candidate-conditioned verification (EXPLORATORY)

**Data:** P8 split (100 dev / 100 eval tasks, R = 2 → 200 states per split per executor model).
- **Candidates:** every verifier sees the *identical frozen* executor candidate (L2 replay, source seed).
- **Independent solvers:** see only the task.
- **Source of numbers:** `results/tables/p10/p10_analysis.json` → `b03`. CIs are 95% task-cluster bootstraps.
- **Confound:** the two nodes run different vLLM versions (0.17.1 vs 0.34.0).

## 1. Verification configurations (eval)

| Config | P/E → verifier | No-verifier accuracy | Final accuracy | Verifier effect [95% CI] | C→I \| C | I→C \| I | False accept (wrong among accepted) | Flag AUROC |
|---|---|---:|---:|---|---:|---:|---:|---:|
| M0 | Qwen → Qwen | .655 | .540 | **−.115 [−.185, −.050]** | .252 | .145 | .293 | .557 |
| M2 | Qwen → Mistral | .655 | .335 | **−.320 [−.395, −.245]** | .504 | .029 | .358 | .490 |
| M1 | Mistral → Mistral | .380 | .235 | **−.145 [−.215, −.080]** | .500 | .073 | .509 | .567 |
| M3 | Mistral → Qwen | .380 | .435 | +.055 [−.005, .115] | .184 | .202 | .389 | .677 |

**Independent single-agent accuracy:** Qwen .725 [.640, .805]; Mistral .395 [.310, .485].

On dev, the same pattern holds:

| Config | Verifier effect on dev |
|---|---|
| M0 | −.09 |
| M2 | −.295 |
| M1 | −.155 |
| M3 | **+.06 [.01, .11]** |

**Reading:**
- A rewriting verifier lowered accuracy in every configuration except one: a **stronger** model (Qwen) verifying a **weaker** model's candidates (M3). There the effect is small and positive (dev CI excludes 0; eval CI includes 0).
- A weaker verifier on a stronger executor (M2) is the most harmful configuration: it damages half of the correct candidates.
- **Heterogeneity helps only in the strong-checks-weak direction.** Even then, M3 (.435) is far below simply using the stronger model alone (.725 single).

## 2. Candidate-conditioned vs independent verification (eval)

| | Qwen executor (other = Mistral) | Mistral executor (other = Qwen) |
|---|---:|---:|
| Base rate, candidate correct | .655 | .380 |
| **Independent:** other model's own answer agrees | .465 of states | .450 |
| P(correct \| independent agree) | .731 | **.789** |
| P(correct \| independent disagree) | .589 | **.046** |
| AUROC (agreement → correct) | .578 | **.890** |
| **Candidate-conditioned:** cross verifier accepts | .335 | .360 |
| P(correct \| cross accept) | .642 | .611 |
| P(correct \| cross flag) | .662 | .250 |
| AUROC (accept → correct) | .490 | .677 |
| Anchoring check: wrong candidates accepted by the cross verifier | .348 | .226 |
| …vs the same wrong answer independently reproduced by the other model | .362 | .153 |

**Reading:**
- **Agreement is not correctness.**
  - When a weak model agrees with a strong independent solver, its answer is usually right (.79).
  - When the strong model agrees with a weak independent solver, that says little (.73 vs base .655).
  - The value of agreement depends on the reliability of the *other* party.
- **Independent solving beats candidate-conditioned checking** as a correctness signal, by a wide margin, in the direction where the other model is stronger (AUROC .890 vs .677).
- **Anchoring:** the Qwen verifier accepts 22.6% of wrong Mistral candidates, while Qwen solving independently reproduces the same wrong answer in only 15.3%. Seeing the candidate makes the verifier more likely to endorse a wrong answer than independent solving would predict. This is consistent with anchoring. It is exploratory, and the two quantities are not from paired draws of one process.
- With the weak Mistral verifier there is no anchoring difference (.348 vs .362).

## 3. Overhead (eval, means per state)

| Component | Tokens | Latency (ms) |
|---|---:|---:|
| Qwen chain (3 calls) | 3,376 | 10,638 |
| Mistral chain | 3,975 | 15,320 |
| Mistral verifier on a Qwen candidate | 1,308 | 3,270 |
| Qwen verifier on a Mistral candidate | 1,216 | 2,299 |
| Qwen independent solve | 1,026 | 3,683 |
| Mistral independent solve | 1,145 | 4,668 |

Calibration of Qwen logprob P(candidate correct) on the Qwen candidates is in `b03.*.calibration_qwen_logprob_p_cand` (see also P8-B02).
