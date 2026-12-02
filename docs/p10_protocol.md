# P10 protocol: cross-model replication, heterogeneous verification, prompt robustness, recovery feasibility

**Frozen:** 2026-12-02, about 12:40 UTC (P10-B01). It was frozen before any P10 experiment other than the 54-call Mistral dev qualification, which is format-only, on pilot prompt_dev tasks.

**Unchanged:** all P7/P8/P9 protocols, results and analyses.

**Status of the results:**
- Nothing in P10 is confirmatory for the original hypotheses.
- The Mistral replication (§2) applies the frozen P7 plan *unchanged* to a second model family, and is labelled **cross-model replication**.
- Everything else is exploratory.

## 1. Infrastructure and models

| Node | Model | Revision | vLLM | Endpoint (env only) |
|---|---|---|---|---|
| gpu-node-1 | Qwen2.5-7B-Instruct | a09a3545… | 0.17.1 (unchanged) | `AFB_QWEN_BASE_URL` |
| gpu-node-2 | Mistral-7B-Instruct-v0.3 | c170c708… | **0.34.0** (installed on the host; not changed) | `AFB_MISTRAL_BASE_URL` |

- **gpu-node-2 server start:** the server was not running. With the user's approval, it was started with the deployment guide's exact command (`--dtype float16 --max-model-len 4096 --gpu-memory-utilization 0.85`) plus `HF_HUB_OFFLINE=1`. Nothing was downloaded or reconfigured, and the server stays up after P10.
- **Engine-version confound:** the vLLM version differs across nodes. Cross-model differences therefore include this confound (sampling kernels and structured-output backend).
- **Mistral qualification** (`p10_mistral_qual`): invalid output 1.85% (1/54) with the v1 prompts and `server_json_schema`. This passes the frozen ≤ 5% rule.
- **Traffic:** every GPU session runs with a per-node traffic monitor (Δ counter = own calls).
- **Calls:** a global ledger across both nodes; ceiling 36,000.

## 2. B02: Mistral replication of the frozen P7 study

- **Configs:** `configs/experiments/p10_mistral_sources.yaml` and `configs/injection/p10_mistral_v2.yaml`. They are identical to the frozen P7 configs except for the name and the model; diffs are recorded in `block_tracking`. Both are gated by approval records.
- **Tasks:** the same 200 P7 tasks, with R = 3 and the same seeds, prompts, sampling and protocol v2 grid. Applicability is decided by the frozen operators on Mistral's own messages.
- **Analysis:** the frozen analysis plan (`configs/analysis/main_study_v1_analysis_plan.json`) applied unchanged with the frozen record extractor.
- **Replication criterion** (fixed now):
  - Hx replicates if the frozen decision rule holds on Mistral (Holm p < .05 and estimate > 0).
  - S1 replicates if its interaction is positive with a CI excluding 0.
- **Also reported descriptively:**
  - the Qwen − Mistral difference in each estimand (task-level, over the tasks applicable for both models; task bootstrap);
  - placebo churn;
  - verifier-induced degradation (VID).
- **Non-replication** is a result, not a failure.
- **Budget:** ≤ 21,000 calls (the P7 ceiling), with the same plan-time and run-time stop rules.

## 3. B03: heterogeneous verification (P8 split: 200 tasks, R = 2 → 400 states per executor model)

| Config | P / E | Verifier | Source |
|---|---|---|---|
| M0 | Qwen | Qwen | existing `p8_b3` reps 0–1 |
| M1 | Mistral | Mistral | `p10_mistral_p8_b3` |
| M2 | Qwen | Mistral | `configs/p10/xverify_m2.yaml`: Mistral verifier on the **identical frozen Qwen candidates** of M0 (L2 replay, source seed) |
| M3 | Mistral | Qwen | `configs/p10/xverify_m3.yaml`: Qwen verifier on the identical frozen Mistral candidates of M1 |

- **No-verifier baselines:** the executor candidate of M0 (Qwen) and of M1 (Mistral).
- **Verification mechanisms:**
  - **A. Candidate-conditioned:** the verifier sees the candidate (M0–M3).
  - **B. Independent solving:** the other model solves the task alone, never seeing the candidate. Mistral: `p10_mistral_p8_single`. Qwen: existing `p8_topology` `b0_single`. Both R = 2, with independent runs.
- **Metrics** (task-cluster bootstrap CIs; eval split primary, dev reported):
  - accuracy;
  - verifier transitions; harmful revision C→I; successful correction I→C;
  - false acceptance (both denominators);
  - detection AUROC of "flagged";
  - cross-model agreement / disagreement rates, for candidate-conditioned agreement (accept) and independent agreement (answer-key match);
  - P(candidate correct | agreement) vs P(candidate correct | disagreement);
  - calibration where a probability exists;
  - tokens and latency.
- **Agreement is never treated as correctness.** Agreement-conditioned accuracy is always reported next to the base rate.
- **Anchoring check:** compare the rate at which the candidate-conditioned verifier accepts a wrong candidate with the rate at which the independent solver reproduces that same wrong answer.
- **Budget:** about 2,400 calls (M1 1,200; Mistral single 400; M2 400; M3 400).

## 4. B04: strengthened prompts, 2 × 2 (Qwen, gpu-node-1)

- **Design:** {original, strengthened} verifier × {original, strengthened} planner/executor. Strengthened prompts are new prompt files in new prompt sets. The v1 files are never edited.
- **Development:** only on `p10_dev` (a subset; ≤ 3 revisions; each logged in the prompts CHANGELOG with measured invalid-output rate and dev accuracy). Prompts are frozen before any `p10_eval` run.
- **Evaluation:** `p10_eval` (100 tasks, R = 2):
  - the four 2 × 2 B3 arms;
  - plus a single agent (v1) and the strong single (v1-p8x);
  - plus the no-verifier candidate of each P/E variant.
- **Primary question (exploratory):** does verifier-induced degradation (C→I | C) persist under the strengthened verifier? Does the verifier still lower accuracy relative to the no-verifier arm under each P/E variant?
- **Budget:** ≤ 3,600 calls (dev ≤ 600).

## 5. B05: recovery-signal feasibility (no new calls; P8-split data from B03, plus P8 signals)

- **Classification:** for every state where executor and verifier answers differ, hidden ground truth is used **offline only** to classify: executor correct / verifier wrong; executor wrong / verifier correct; both wrong; both correct (equivalent answers under the evaluator).
- **Observable predictors:**
  - independent-model agreement with the executor or with the verifier;
  - verifier confidence (logprob score, detection-only confidence);
  - candidate answer changes;
  - reasoning consistency (whether the final answer appears in the candidate's intermediate results);
  - cross-model disagreement.
- **Metrics:** AUROC, AUPRC, Brier, calibration, and **answer-selection accuracy** (choose executor vs verifier answer) vs always-executor, always-verifier and oracle.
- **Feasibility rule** (for proceeding to a learned controller in B06):
  - a signal is "informative for selection" if its selection accuracy on dev disagreement states exceeds always-executor with a dev CI excluding 0;
  - if no signal qualifies, B06 is still run as specified, but learned-controller claims are restricted.
- **Reporting:** if signals detect *that* the two disagree but not *which* is right, this is stated explicitly.

## 6. B06: selective recovery pilot (P10 split; ≤ 5,000 calls)

- **States:** Qwen B3 v1 runs (`p10_qwen_b3`, R = 4) on `p10_dev` (training/tuning) and `p10_eval` (evaluation).
  - Reps 0–1 are states.
  - Reps 2–3 are REPLAN draws.
  - Eval reps 0–1 double as the "original prompts" arm of B04.
- **Logged per state:**
  - REVERIFY (fresh seed, 1 call);
  - RETRY_EXECUTOR (fresh seed; executor + verifier, 2 calls);
  - REPLAN (independent B3, 3 calls);
  - Mistral independent solve (1);
  - Mistral verifier on the candidate (1);
  - logprob score of the candidate and of the final (2 short calls).
- **Answer-selection actions** (0 extra calls given what is already computed):

  | Action | Meaning |
  |---|---|
  | KEEP_EXECUTOR | executor answer, verifier never called (2-call system) |
  | ACCEPT_VERIFIER | verifier final (3-call B3) |
  | REVERT_TO_EXECUTOR | verifier called, then the executor answer restored |

  REVERT_TO_EXECUTOR gives the **same answer** as KEEP_EXECUTOR at one more call. It is reported as a cost difference, not a different algorithm. STOP abstains.
- **Budgets:** extra calls relative to the 2-call planner + executor system, B ∈ {0, 1, 2, 3}, counting **every** call made: verification, signals, independent solving, recovery actions, and the verifier call made before a rollback.
- **Policies:**
  - no verifier (KEEP_EXECUTOR, B0);
  - always verifier (ACCEPT_VERIFIER, B1);
  - random selection between executor and verifier answers (B1);
  - confidence-based selection (B2);
  - cross-model disagreement-based selection (B2, B3);
  - learned risk-aware selection (logistic regression, trained on dev; B1–B3);
  - fixed recovery actions within budget;
  - oracle (offline upper bound).
- **Main question:** can any policy beat **no verifier** (KEEP_EXECUTOR) at a comparable budget on `p10_eval`? It is answered with paired task-level differences and CIs. A negative answer is reported as such.

## 7. B07: RL feasibility (decision document; no training)

Inputs: B05/B06. Decision questions:
- Do signals predict which candidate is correct?
- Do extra actions improve outcomes net of damage?
- Is the gain worth the cost?
- Is there a sequential structure beyond single-step selection?

Recommendation ladder: supervised selection / contextual bandit → constrained bandit → sequential RL. Sequential RL is recommended only if the evidence shows a genuine sequential decision problem.

## 8. Budgets and stops

| Block | Planned calls (max) |
|---|---:|
| B02 replication | ≤ 21,000 (expected ≈ 17–18K) |
| B03 | ≈ 2,400 |
| B04 | ≤ 3,600 |
| B06 pilot | ≤ 5,000 (hard) |
| **Global ceiling** | **36,000** |

- **Duration:** ≤ 8 h.
- **Stops:** background traffic on either node; serving change (preflight per session); invalid output > 5% in a session; audit or trace-integrity failure; ceiling reached.
- **Scope reductions:** outcome-independent, in reverse priority order: B04 strong-single baselines → B03 dev reps → B06 dev REPLAN draws.

## 9. Gate G10 (integrity and completeness, not results)

| # | Criterion |
|---|---|
| G10.1 | Protocol frozen before experiments. The replication configs differ from the frozen P7 configs only in name and model (diff recorded) |
| G10.2 | All namespaces complete or reduced by a documented rule; audits pass; traffic clean on both nodes; global ceiling respected |
| G10.3 | No ground truth, labels or task IDs in runtime features or agent contexts. P7 tasks are not used for training or tuning |
| G10.4 | Prompts frozen on `p10_dev` before `p10_eval` |
| G10.5 | Analyses reproducible (byte-identical rerun); figures and tables generated from result files; paper claims machine-checked |
| G10.6 | All historical results, configs and tags unchanged (checksums, namespace digests) |
| G10.7 | Regression tests, lint and checksums pass. Reports exist for all deliverables |
