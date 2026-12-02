# P8-B05: recovery risk prediction (EXPLORATORY)

**Training and testing:**
- Train / validate on P8 dev (200 states, 5-fold GroupKFold by task); fit on all of dev; test once on P8 eval (200 states).
- 18 observable features in 5 groups (verifier, detection-only, logprob, structure, domain). An assertion rejects any feature whose name matches label, outcome, reference or ID patterns.

**Models:**
- logistic regression: standardised, L2; pre-specified for the policy;
- random forest: 300 trees, minimum leaf 5;
- sklearn histogram gradient boosting.

**XGBoost was not available:** its wheel needs the system `libomp`, which was not installed (no system changes).

**Environment:** ephemeral scikit-learn 1.9.1 (`uv run --with`). Project dependencies are unchanged.

**Source of numbers:** `results/tables/p8/p8_ml.json`.

## Eval performance (AUROC / AUPRC / Brier; positives in parentheses)

| Target | Logistic regression | Random forest | Hist. GB |
|---|---|---|---|
| Candidate wrong (69) | .692 / .539 / .212 | .714 / .583 / .197 | .645 / .486 / .233 |
| Final wrong (92) | .759 / .690 / .204 | .769 / .714 / .195 | .766 / .707 / .201 |
| REVERIFY improves (17) | .773 / .242 / .085 | .808 / .309 / .070 | .837 / .324 / .080 |
| REVERIFY damages (21) | .464 / .099 / .120 | .602 / .136 / .098 | .616 / .143 / .109 |
| RETRY improves (35) | .563 / .259 / .162 | .783 / .376 / .130 | .656 / .288 / .162 |
| RETRY damages (25) | .532 / .205 / .112 | .519 / .176 / .113 | .494 / .153 / .126 |
| REPLAN improves (28) | .780 / .423 / .104 | .819 / .406 / .105 | .755 / .290 / .126 |
| REPLAN damages (25) | .508 / .152 / .116 | .502 / .144 / .115 | .434 / .160 / .129 |

**Single-signal baselines** (eval AUROC, no fitting):

| Target | Signal | AUROC |
|---|---|---:|
| Final wrong | verifier "revise" | .667 |
| Final wrong | logprob P(final correct) | .639 |
| Candidate wrong | logprob P(candidate correct) | .637 |
| Candidate wrong | prompted confidence | .558 |

**Feature-group ablation** (logistic regression, final wrong):
- All features: .759.
- Without verifier features: .557.
- Verifier features only: .770.
- Logprob only: .650. Structure only: .545. Detection-only only: .538.

The verifier's own behaviour (decision, whether it changed the answer, rationale length) carries almost all the signal. The logprob score adds little on top of it.

**Cross-domain transfer** (logistic regression, final wrong):

| Train → test | AUROC |
|---|---:|
| GSM8K → GSM8K | .732 |
| HotpotQA → HotpotQA | .728 |
| GSM8K → HotpotQA | .552 |
| HotpotQA → GSM8K | .778 |

Transfer is asymmetric. Training on GSM8K does not transfer to HotpotQA.

**Calibration:** the reliability curve for logistic-regression P(final wrong) is in `p8_ml.json` (`eval_calibration`) and in figure 10.

## Conclusions

- **Whether the current answer is wrong** is moderately predictable (AUROC ≈ .76). This beats any single signal (≤ .67).
- **Whether an action will improve a wrong answer** is moderately predictable for REVERIFY and REPLAN (.77–.84), but positives are rare (17–35), so AUPRC is low.
- **Whether an action will damage a correct answer is not predictable from these features** (AUROC ≈ .43–.62). That is the hardest and most important target for safe recovery.
- **Model complexity:** the random forest and gradient boosting do not consistently beat logistic regression. Differences are within what 200 test states can resolve.
- **Downstream use:** in B04, the logistic-regression risk-aware policy achieved the only CI-excluding-0 net gain (+.06 at B2). It did so mostly by declining to act, which avoids the unpredictable damage.
