# Overnight completion report: P7, P8, P9 (2026-12-02)

**Window:** 02:20:49 to ≈04:52 UTC, about 2 h 31 min of the 12 h allowance.
- **Compute:** gpu-node-1 only, with preflight before each session. gpu-node-2 was not touched. No serving changes, downloads, cloud or paid APIs.
- **Git:** nothing was pushed. Local tags `p7-g7-pass`, `p8-g8-pass` and `p9-g9-pass`.

## 1. Gate status

| Phase | Gate | Status | Report |
|---|---|---|---|
| P7 confirmatory main study | G7 | **PASS** | `docs/p7_g7_report.md`, `docs/p7_results.md` |
| P8 exploratory research | G8 | **PASS** (integrity / reproducibility / completeness; several results negative) | `docs/p8_g8_report.md` |
| P9 consolidation | G9 | **PASS, with the documented limitation that live cross-model validation is BLOCKED** (criterion G9.1's live part applies only if an alternative model is available locally; criteria fixed in `docs/p9_plan.md`) | this report |

## 2. Block ETA vs actual

| Block | ETA | Actual | Status | Calls |
|---|---:|---|---|---:|
| P7-B01 preflight + approval | 5–10 min | 1 m 06 s | PASS | 0 |
| P7-B02 regression + mock | 5–10 min | 1 m 15 s | PASS | 0 |
| P7-B03 600 sources | 12–15 min | 13 m 22 s | PASS | 1,800 |
| P7-B04 audit + planning | 3–5 min | 1 m 32 s | PASS | 0 |
| P7-B05 10,019 branches | 62–109 min | 61 m 02 s | PASS | 15,877 |
| P7-B06 integrity audit | 5–10 min | 1 m 07 s | PASS | 0 |
| P7-B07 analysis + G7 | 10–20 min | 1 m 32 s (docs drafted during B05) | PASS | 0 |
| P8 plan / split / harness (CPU, during P7) | — | ≈ 15 min | PASS | 0 |
| P8 GPU collection (B02–B04 data) | ≈ 55–70 min | 55 m 14 s | PASS | 10,390 |
| P8-B01 / B05 / B06 analyses | 15–40 min each | ≈ 1–3 min each (scripts written during P7) | PASS | 0 |
| P8-B07 integration + G8 | 15–25 min | ≈ 1 m (reports) | PASS | 0 |
| P9-B01 cross-model preparation | 15–25 min | ≈ 3 min (during P7) | **BLOCKED** (live); design done | 0 |
| P9-B02 related work | 20–40 min | ≈ 6 min (retrieval agents in parallel, during P7) | PASS | 0 |
| P9-B03 statistical consolidation | 20–40 min | ≈ 2 min | PASS | 0 |
| P9-B04 figures and tables | 20–30 min | ≈ 3 min (script written during P7) | PASS | 0 |
| P9-B05 paper draft | 40–60 min | ≈ 5 min (sections drafted during P7/P8 GPU time) | PASS | 0 |
| P9-B06 reproducibility + G9 | 15–25 min | ≈ 6 min | PASS | 0 |

Most CPU blocks ran far under their ETA because the code and drafts were written while the GPU blocks were running. Exact timestamps are in `docs/block_tracking.jsonl`.

## 3. Confirmatory findings (P7; frozen plan, unmodified)

| | Estimate [95% CI] | Holm p | Verdict |
|---|---|---:|---|
| **H1** F2 at executor→verifier, placebo − fault | **.157 [.112, .202]** (182 tasks) | 2e-5 | Supported |
| **H2** F2 at planner→executor, placebo − fault | **.070 [.031, .109]** (164 tasks) | 6.6e-4 | Supported |
| Clean − fault (H1 / H2) | .150 / .067 | — | Reported separately |
| Clean − placebo (H1 / H2) | −.007 / −.007 (CIs include 0) | — | — |
| **S1** F1 × context interaction | **.266 [.193, .341]** | p < 1e-4 (own α) | Mechanism supported |
| F1 effect, full context | −.023 [−.065, .019] | — | Null |
| Restriction cost, clean | .000 [−.038, .040] | — | Null |
| Propagation (F2, reproduced signature) | 448/847 (L2), 411/794 (L1); coverage .978 / .970 | — | Descriptive |
| Verifier-induced degradation, clean identity | .227; .468 under F2-L2-S1 | — | Descriptive |

**Nulls and negatives:** F1 under full context; small HotpotQA effects (.03 / .02); clean − placebo ≈ 0.

## 4. Exploratory findings (P8; P8 eval split unless labelled P7 data)

- **Verifier comparison:**

  | Arm | Accuracy |
  |---|---:|
  | No verifier | **.655** |
  | Selective revision | .620 |
  | Rewriting verifier | .540 |
  | Detection-only, continuous | = no verifier |

  - Detection AUROC is ≤ .64, and calibration is poor (ECE .32–.35).
  - The rewriting verifier damages .25 of correct candidates and repairs .15 of wrong ones.
  - By domain: GSM8K failures are mainly correction failure and over-revision; HotpotQA failures are mainly detection failure.
- **Topology:**

  | Configuration | Accuracy |
  |---|---:|
  | Single | .725 |
  | SC3 | .750 |
  | Planner + executor | .655 |
  | Single + verifier | .595 |
  | B3 | .540 |
  | Strong single | .650 |

  At 3 calls, B3 trails SC3 by .21 [.145, .285].
- **Selective recovery:**
  - Always-act policies have net gain ≈ 0 and damage 19–23% of correct answers.
  - The risk-aware logistic policy gains **+.06 [.02, .10]** at B2, with degradation .028.
  - The oracle reaches .775.
  - No policy beats removing the verifier.
- **Risk prediction:**
  - Final-answer-wrong AUROC .76 (logistic regression); improvement AUROC .77–.84 (few positives).
  - **Damage AUROC ≈ .43–.62**, i.e. not predictable.
  - Complex models are not consistently better.
  - Transfer from GSM8K to HotpotQA fails (.55).
- **Placebo robustness:**
  - Identity replay agreement is .985 / .997, while placebo flips are .11–.18 (P7 data) and symmetric.
  - P0d (line break) applies to only 43/400 plans at L1.
  - The P7 conclusions are invariant to the reference arm (H1 .150–.162; H2 .063–.074).

## 5. Contributions, related work and novelty

- **Contributions:** see `docs/paper_contributions.md`. C1–C5 are supported with the stated wording constraints; recovery and prediction are partial or negative.
- **Related-work overlap** (`docs/p9_novelty_matrix.md`):
  - High with arXiv:2610.15459: message faults in a verifier chain, task-clustered bootstrap, sign-flip tests, Holm.
  - High with arXiv:2609.36855: upstream override on HotpotQA.
  - Established elsewhere: harmful correction (SCoRe, DISC), budgeted selective verification (SeVRA, AVA), bandit / RL routing.
- **Remaining candidate gaps** ("not found in the work reviewed"):
  - a content-level placebo reference arm;
  - per-branch reference-validated typed corruption;
  - a within-chain location contrast under a common placebo;
  - a context-redundancy mechanism test;
  - multi-role budgeted recovery with fully logged action outcomes.
- **Unresolved literature items:**
  - "CoRL" was not identified; it is likely the Conference on Robot Learning.
  - The MAST venue is unconfirmed.
  - AVA's full text could not be read.

## 6. Paper and follow-up

- **Paper draft:** `paper/multiagentfail_draft.md`, about 3.5K words, all 15 sections.
  - Title revised to match the findings: "Placebo-Controlled Fault Injection in a Multi-Role LLM Workflow: Corrupted Handoffs, Harmful Verification, and the Limits of Selective Recovery".
  - 42/42 numeric claims machine-checked (`scripts/p9_verify_paper.py`).
  - 10 figures and 6 tables generated from audited files.
- **RL follow-up:** `docs/rl_followup_design.md` (design only, no training). It starts with a contextual bandit.
  - **Missing data:** repeated draws per action, multi-step sequences, recovery on fault states, logged propensities, and a REVERT-TO-CANDIDATE action.
  - **Readiness:** a pilot needs about 3–5K calls.

## 7. Resources

| | Calls | Input tokens | Output tokens | GPU (gpu-node-1) |
|---|---:|---:|---:|---|
| P7 | 17,677 / 21,000 | 16.93 M | 1.31 M | 74.4 min |
| P8 | 10,390 / 15,000 | 10.66 M | 0.84 M | 55.2 min |
| P9 | 0 | 0 | 0 | 0 |
| **Total** | **28,067 / 36,000** | **27.59 M** | **2.15 M** | **≈ 130 min** |

- All usage is server_reported, with 0 unavailable.
- All 8 measured GPU sessions were traffic-clean: counter delta = own calls, 0 unexplained.
- Paid cloud: $0. Downloads: none (Python wheels for ephemeral scikit-learn and matplotlib only).

## 8. Tests and audits

- **Tests:** `make test` 311 passed; Docker 14/14 (P7-B02); lint clean.
- **Audits:** all experiment namespaces pass (E0, P4/P5 real and mock, P7 sources, injections real and mock, P8). 13/13 historical namespace digests unchanged.
- **Checksums:** frozen package 37/37 OK; P7 tables 9/9; P8 tables 13/13; final artefact manifest `data/manifests/final_artifacts.sha256`.
- **Secrets scan:** no hostname, endpoint, key or email in tracked files.
- **Largest tracked file:** P7 branch records (6.5 MB; derived, no traces or references; D-057).

## 9. Commits and tags (local only)

| Commit | Content |
|---|---|
| `e933331`, `33e7fa4` | P8 plan and harness, pre-execution |
| `4c7d8bc` | P7; tag `p7-g7-pass` |
| `eeaaf79` | P8; tag `p8-g8-pass` |
| P9 commit | P9; tag `p9-g9-pass` |

## 10. Remaining blockers and recommended next actions

1. **Cross-model validation (BLOCKED).** Authorize one alternative open model (download to gpu-node-1) or Bedrock. The design reuses frozen upstream messages (`docs/p9_cross_model_design.md`).
2. **Confirm the venues** of MAST and SCoRe, read AVA's full text, and re-read the summary-only numbers before submission.
3. **Decide whether to strengthen the verifier and multi-role prompts.** P8's negative topology result may be prompt-specific. Any change needs a new versioned protocol; the P7 results stay as they are.
4. **Recovery follow-up pilot:** add the REVERT-TO-CANDIDATE action, ≥ 3 draws per action and logged propensities, on new tasks (≈ 3–5K calls).
5. **Optional:** deposit the preregistration externally for future studies. The P7 preregistration cannot be deposited retroactively.
