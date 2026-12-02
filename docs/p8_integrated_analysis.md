# P8-B07: integrated accuracy–cost analysis and updated contribution assessment (EXPLORATORY)

All points below are on P8 eval (100 tasks, R = 2), with the same model. Calls are per task-run, and tokens are server-reported. The sources are the B02, B03 and B04 sections of `results/tables/p8/p8_analysis.json`.

| Configuration | Calls | Tokens | Accuracy |
|---|---:|---:|---|
| T0 single | 1 | 1,026 | .725 [.645, .805] |
| T0-SC3 self-consistency | 3 | 3,083 | **.750 [.670, .825]** |
| T0+ strong single | 1 | 1,086 | .650 |
| T1 planner + executor (= V0, no verifier) | 2 | 2,230 | .655 |
| T2 single + verifier | 2 | 2,195 | .595 |
| V4 selective revision | 3.24 | 3,390 | .620 |
| T3 B3 chain (rewriting verifier) | 3 | 3,376 | .540 |
| B3 + risk-aware recovery (B2) | 4.45 incl. signal | 3,376 + 434 | .600 [.520, .680] |
| B3 + always-RETRY | 5 | 3,376 + 2,296 | .590 |
| B3 + oracle recovery (B3; upper bound) | 3.41 | — | .775 |

**Accuracy–cost reading** (for this 7B model and these tasks):
- Single-agent configurations dominate the frontier. Multi-role chains add calls and lose accuracy, with the rewriting verifier as the largest single source of loss.
- Selective recovery recovers part of the verifier's damage at modest cost, but stays below simply not verifying.
- The oracle gap (.54 → .775) shows that much of the loss is recoverable *in principle*. The missing ingredient is predicting damage (AUROC ≈ .5).

## Updated contribution assessment

| Candidate contribution | Evidence | Status |
|---|---|---|
| Placebo-controlled confirmatory estimates of semantic fault effects at two handoffs | P7: H1 .157, H2 .070 (Holm-significant). Placebo vs identity reference changes neither conclusion | **Supported** as a confirmatory finding plus a validated measurement protocol. The placebo is a passed robustness check, not an effect-changing correction |
| Identity replay understates perturbation noise | P7/P8: identity agreement ≥ .985 vs placebo flips .10–.18, symmetric | **Supported** (exploratory, large n) |
| Context redundancy masks information loss | P7 S1: interaction .266; F1 under full context is null; clean restriction cost .000 | **Supported** (key secondary, pre-registered) |
| A rewriting verifier is a failure channel, amplified by corrupted reasoning | P7: VID .227 clean vs .468 under F2-L2-S1. P8: −.115 accuracy vs no verifier | **Supported** for this system. Prior work establishes harmful correction in general, so this is a quantification under controlled faults, not a discovery |
| Detection-only / continuous verifiers as fixes | P8 B02: no accuracy gain; AUROC ≤ .64; poor calibration | **Not supported** (negative result) |
| Multi-role workflows vs single agent | P8 B03: single and SC3 beat every multi-role chain | **Negative result** for these workflows (exploratory; one model and prompt family) |
| Budget-constrained selective recovery | P8 B04: risk-aware +.06 [.02, .10] at B2 with degradation .028; naive policies ≈ 0 | **Partially supported**: small gain, mainly from avoiding damage. Large oracle gap. Below the no-verifier arm |
| Damage prediction for recovery actions | P8 B05: AUROC ≈ .43–.62 | **Not supported**. This is an open problem and motivates the follow-up |
| Cross-model generalization | None | **BLOCKED** (no alternative model) |
