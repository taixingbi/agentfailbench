# P11: Controller feasibility (RQ5)

Evidence class: **P11** (exploratory). Generated from `p11_analysis.json` (`learned_controller`) and the B06 pilot.

## 1. Deterministic controller (deployed)

- **Actions:** RETURN_EXECUTOR, RETURN_RESAMPLE, ESCALATE_TO_STRONG_VERIFIER, REQUEST_THIRD_SAMPLE, REVERT_TO_EXECUTOR, ABSTAIN (variant only), STOP.
- **Inputs:** answer keys, message views, the strong verifier's selection, and the remaining budget. **No** ground truth, references, fault labels, severities or outcomes; the isolation tests enforce this.
- **Live operation (B06):** decisions are identical to offline replay, budgets are enforced, the trace hash chain is valid, and calls reconcile with the server counter.
  - Live pilot: accuracy 0.750 vs A alone 0.700 at 3.625 mean calls (40 dev tasks; descriptive).

## 2. Can observable signals pick the better candidate on disagreement? (learned selector, dev → eval)

A logistic regression was trained on **dev** disagreement states only, using observable features (no labels as inputs). It predicts whether the resample is better than A, and it is evaluated once on eval disagreements.

| Quantity | Value |
|---|---:|
| dev training states | 63 |
| eval disagreement states | 81 |
| AUROC (resample better), eval | 0.695 |
| always-A accuracy on eval disagreements | 0.247 |
| fixed AMTV rule accuracy on eval disagreements | 0.407 |
| learned selector accuracy on eval disagreements | 0.321 |

## 3. Assessment

- Observable signals carry information: disagreement detects errors well (B03), and the learned selector's AUROC is above chance. However, the **choice** among disagreeing candidates remains hard.
- With only tens of dev disagreement states, the learned selector does not beat the fixed rule on eval. A learned controller is **not** justified at this data scale. See `docs/p11_rl_followup_proposal.md`, which is design only.
- The controller is not production-ready. It is a research reference implementation evaluated on two QA/math datasets with 7B models.

