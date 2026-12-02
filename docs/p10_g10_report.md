# Gate G10 report: P10 (cross-model replication, heterogeneous verification, prompt robustness, recovery pilot)

Date: 2026-12-02. All times are **New York (ET)**; machine logs keep UTC. **Decision: G10 PASS.**

**Scope:**
- P10 ran on both GPUs: gpu-node-1 (Qwen2.5-7B) and gpu-node-2 (Mistral-7B, server started with user approval).
- The remaining CPU-only work ran under the user's window extension, with **no model calls**.
- P7–P9 results and frozen protocols are unchanged.
- Nothing was pushed.

## 1. Blocks (ETA vs actual, ET)

| Block | ETA | Actual | Duration | Status | Calls | Node / model |
|---|---:|---|---|---|---:|---|
| B01 preflight + protocol freeze | 10–20 min | 7:30–7:40 AM | 10 min | PASS | 61 | both |
| B03 heterogeneous verification | 30–60 min | 7:39–8:10 AM | 31 min | PASS | 2,400 | node-2 Mistral (2,000) + node-1 Qwen (400) |
| B05 recovery-signal feasibility | 20–40 min | 8:07–8:10 AM | 3 min | PASS | 0 | CPU |
| B04 strengthened prompts (dev + eval) | 40–80 min | 7:40–8:26 AM (GPU); analysis 5:24–5:26 PM | 46 min GPU + 1.5 min | PASS | 3,400 (incl. 600-call original arm from `p10_qwen_b3`) | node-1 Qwen |
| B02 Mistral replication | 75–150 min | 7:59–10:03 AM (GPU); finalize 5:23:43–5:24:28 PM | 2 h 04 min GPU + 45 s | PASS | 16,569 | node-2 Mistral |
| B06 selective-recovery pilot | 30–60 min | 8:25–8:33 AM and 10:03–10:11 AM (GPU); analysis 5:24–5:26 PM | 16 min GPU + 1.5 min | PASS | 4,800 | both |
| (idle gap) | — | 10:11 AM–5:23 PM | ≈ 7 h 12 min | — | 0 | No session activity after a session restart. Window extended by the user |
| B07 RL feasibility | 20–40 min | 5:26:10–5:27:20 PM | 70 s | PASS | 0 | CPU |
| P11 design (design only) | — | 5:27:20–5:28:09 PM | 49 s | PASS | 0 | CPU |
| B08 statistics, figures, paper, G10 | 30–60 min | 5:28:45–≈5:33 PM | ≈ 5 min | PASS | 0 | CPU |

Total GPU time on the two nodes, concurrent: **7:30–10:11 AM (2 h 41 min)**.

**Calls** (global ceiling 36,000):

| | Calls |
|---|---:|
| B02 replication | 16,569 (cap 21,000) |
| Pilot | 4,800 (cap 5,000) |
| B04 (dev 600, eval arms 1,800, baselines 400, plus the 600-call original arm) | 3,400 |
| B03 | 2,400 |
| B01 probes and qualification | 61 |
| **Total** | **27,230** |

All usage is server_reported.

## 2. Acceptance criteria (`docs/p10_protocol.md` §9)

| # | Criterion | Evidence | Status |
|---|---|---|---|
| G10.1 | Protocol frozen before experiments; replication configs differ only in name and model | Protocol frozen at 7:40 AM, after only the 54-call qualification. Config diffs recorded (P10-B01) | PASS |
| G10.2 | Namespaces complete; audits ok; traffic clean on both nodes; ceilings respected | 17 experiment namespaces audit ok (0 missing, 0 unscored). Replication `inject-audit` ok (9,442; 0 label / canary hits). 4 branch namespaces: 2,000/2,000, 0 trace-hash mismatches, 0 label hits. Signals 800/800. **All sessions clean** (Δ counter = own calls). 27,230 ≤ 36,000 | PASS |
| G10.3 | No ground truth, labels or task IDs in runtime features; no training on P7 tasks | Pilot and selection features are `obs_*` / answer keys only. Fitting uses `p10_dev` (pilot) and P8 dev (B05). P7 data used only for the replication comparison | PASS |
| G10.4 | Prompts frozen on dev before eval | Freeze 8:05 AM (D-059); first eval arm 8:07 AM. Dev spend 600 (cap 600) | PASS |
| G10.5 | Reproducible; figures and tables from result files; paper claims checked | Frozen-plan replication output byte-identical on rerun. `p10_analysis.json`, `tables_p10.md` and `values_p10.json` byte-identical on rerun. **55/55** paper claims machine-checked (`results/tables/p10/paper_claim_check.json`) | PASS |
| G10.6 | Historical results unchanged | Frozen P6 package 37/37. P7 9/9. P8 13/13. Historical namespace digests 13/13. P8 records regenerate identically. No diff vs `p9-g9-pass` for P6–P9 result files and frozen configs. The P9 claim-check result was restored after an accidental overwrite (see §4) | PASS |
| G10.7 | Regression, lint, checksums, reports | `make test` 312 passed; Docker 14/14; `make lint` clean (after `ruff format`). P10 tables 54 files checksummed (`results/tables/p10/p10_checksums.sha256`). Reports below | PASS |

## 3. Deliverables

| Deliverable | File |
|---|---|
| Cross-model replication report | `docs/p10_replication_report.md` |
| Heterogeneous verification and independent-vs-candidate-conditioned report | `docs/p10_heterogeneous_verification_report.md` |
| Prompt robustness report | `docs/p10_prompt_report.md` |
| Recovery-signal feasibility report | `docs/p10_recovery_signal_feasibility.md` |
| Selective-recovery pilot report | `docs/p10_selective_recovery_report.md` |
| RL feasibility assessment | `docs/p10_rl_feasibility.md` |
| Updated novelty assessment | `docs/p10_novelty_update.md` (+ `docs/paper_contributions.md` P10 update) |
| Updated paper draft | `paper/multiagentfail_draft.md` (§11b; abstract, discussion, limitations) |
| Figures and tables | `paper/figures/fig11–fig14`, `tables_p10.md`, `values_p10.json` (`scripts/p10_figures.py`) |
| P11 design | `docs/p11_design_adaptive_multitier_verification.md` (design only) |

## 4. Deviations, errors found and fixed, and limitations

1. **Idle gap.** After a session restart (about 8:12 AM), background-completion notifications no longer arrived, and no work happened from 10:11 AM to 5:23 PM. The 8-hour window was exceeded; the user extended it for CPU-only work. No GPU work ran outside the window.
2. **gpu-node-2 server.** It was not running and was started with the user's approval (D-058). vLLM 0.34.0 vs 0.17.1 on node 1 is a confound for cross-model contrasts.
3. **Records bug.** A patch had placed the pilot's resample fields into the heterogeneous table. It was found when the pilot analysis failed and fixed before any report used it. The B03/B05 numbers were re-verified as unchanged.
4. **Rounding.** Two hand-typed values (.106 → .105, .891 → .890) were corrected to the machine-formatted values. The paper checker now covers P10 claims.
5. **P9 artefact overwrite.** Re-running the claim checker overwrote `results/tables/p9/paper_claim_check.json`. It was restored from `p9-g9-pass`, and P10 checks now write to `results/tables/p10/`.
6. **Pilot design change after the B05 review** (same-model resample added; D-060). This was permitted by the protocol and is documented.
7. **Post-hoc ablation.** The no-verifier executor-vs-resample selector was added after the eval results were seen. It is labelled and excluded from best-policy selection.
8. **No-op resume replaced.** The no-op resume check for the replication was replaced by audits, to avoid any endpoint contact during CPU-only work.
9. **Tracked records file.** The replication records table (6.2 MB) is tracked, like the P7 records (D-057 rationale).
10. **Scope limits.** Exploratory P10 results rest on 100 eval tasks (R = 2) with single draws per action. Self-consistency at matched calls was not run in the pilot.

## 5. Negative and null results (reported as such)

- **Non-replicating patterns:**
  - the location ordering (Mistral L1 ≥ L2);
  - the domain pattern (Mistral larger in HotpotQA);
  - the L2-S1 effect on Mistral (.037 [−.002, .076]);
  - the S1 interaction magnitude (halved).
- **Heterogeneous verification:** weak-checks-strong is very harmful (−.32). Strong-checks-weak gives only +.055 [−.005, .115] on eval.
- **Strengthened verifier:** harm is removed (−.010) but there is no net benefit. Strengthened planner/executor prompts do not remove verifier harm (−.075). No multi-role arm beats the single agent.
- **Signals and actions:**
  - logprob scores, detection-only confidence and Mistral signals do not identify the correct answer;
  - at budget 1 no policy beats removing the verifier;
  - retry, replan and reverify are harmful;
  - there is no evidence of a sequential decision problem, so RL is not recommended.

## 6. Decision

All G10 criteria pass. Local commit and annotated tag `p10-g10-pass`. **Not pushed.** P11 is design only and was neither implemented nor executed.
