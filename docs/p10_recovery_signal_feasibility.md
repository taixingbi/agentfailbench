# P10-B05: recovery-signal feasibility (EXPLORATORY)

**Question:** before building a learned recovery controller, do runtime signals tell us **which** answer to keep when the executor and the verifier disagree?

**Data:** Qwen executor candidates on the P8 split, verified by the Qwen verifier (M0) and by the Mistral verifier (M2).
- **Disagreement:** a state where the answer keys of candidate and final differ.
- **Ground truth:** used offline only, to label outcomes.
- **Source of numbers:** `results/tables/p10/p10_analysis.json` → `b05`.

## 1. Disagreement classes

| Verifier | Split | States | Disagreements | Executor ✓ / verifier ✗ | Executor ✗ / verifier ✓ | Both ✗ |
|---|---|---:|---:|---:|---:|---:|
| Qwen (M0) | dev | 200 | 50 | 28 | 10 | 12 |
| Qwen (M0) | eval | 200 | 61 | **33** | **10** | 18 |
| Mistral (M2) | dev | 200 | 105 | 64 | 5 | 36 |
| Mistral (M2) | eval | 200 | 105 | **66** | **2** | 37 |

When the answers differ, the executor is right about 3 times more often than the Qwen verifier, and about 30 times more often than the Mistral verifier. "Both equivalent-correct" cannot occur, because the answer keys differ by definition.

## 2. Which signals say which answer is right?

**AUROC for "verifier answer correct"** among disagreements where exactly one answer is correct (Qwen verifier; dev n = 38, eval n = 43):

| Signal | Dev | Eval |
|---|---:|---:|
| **Same-model independent resample (Qwen single) agrees with verifier minus agrees with executor** | **.871** | **.846** |
| Mistral independent solve, same contrast | .654 | .682 |
| Logprob P(final) − P(candidate) | .646 | .621 |
| −Detection-only confidence | .730 | .553 |

**Selection accuracy on disagreement states** (eval; always-executor .541, oracle .705):

| Rule | Selection accuracy | Gain over always-executor [95% CI] |
|---|---:|---|
| Pick the answer the Qwen resample supports (tie → executor) | .607 | +.066 [−.031, .172] (dev: **+.140 [.039, .255]**) |
| …the Mistral independent solve supports | .557 | +.016 [−.033, .081] |
| Higher logprob score | .508 | −.033 [−.161, .088] |
| Always verifier | .164 | −.377 [−.589, −.161] |

**Mistral verifier (M2):**
- Selection gains are near zero (resample rule +.010 eval).
- The high eval AUROCs (≥ .98) rest on only 2 verifier-correct states, so they are not interpretable.

## 3. Conclusion

- **Uncertainty versus direction.**
  - Disagreement itself flags uncertainty: about 30% of states for the Qwen verifier.
  - Most signals cannot tell **which** answer is right. Logprob scores, detection-only confidence and a weaker model's independent answer are near chance for this purpose.
- **The exception:** a **same-model independent resample** discriminates well (AUROC ≈ .85). Its selection gain qualified under the pre-specified dev rule and is positive but not significant on eval.
  - Mechanistically, this is closer to self-consistency voting than to verification.
- **Base rates dominate.** Because the executor is right in most disagreements, "always keep the executor" is a strong baseline. A selector must beat it, not merely beat "always verifier".
- **Consequence for B06:** the pilot was extended with the same-model resample (D-060). Learned-controller claims are restricted to what this signal supports.
