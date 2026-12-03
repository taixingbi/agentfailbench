# P11 consolidated final report: Adaptive Multi-Tier Verification and System-Level Failure Injection

Written for the project owner and reviewers. All times are America/New_York (ET); machine logs stay in UTC. Every number is rendered from result files by `scripts/p11_reports.py`.

## 1. Outcome in one paragraph

We built a non-rewriting adaptive multi-tier verification (AMTV) reference architecture: an independent same-model resample, then a pairwise strong verifier on disagreement, then a third sample, under a deterministic, budgeted controller that only selects existing candidates. We evaluated it under matched budgets against baselines B0–B9 and under placebo-controlled system-level faults, on a new split (200 dev / 300 eval) with Qwen2.5-7B and Mistral-7B. **AMTV did not beat adaptive self-consistency** (H11-1 -0.017 [-0.047, 0.010] (n=300), not supported). ASC was also cheaper. **AMTV did avoid most of the damage the rewriting verifier does** (H11-2 0.114 [0.062, 0.171] (n=210), supported). It was also **more robust to injected handoff faults** (H11-3 DID 0.080 [0.031, 0.130] (n=265), supported). The strong-verifier tier added no accuracy over a plain third sample (-0.003 [-0.033, 0.027] (n=300) Qwen; 0.000 [-0.027, 0.027] (n=300) Mistral; exploratory). Gate G11 (integrity): **PASS**.

## 2. Research questions

| RQ | Answer (evidence) |
|---|---|
| RQ1: does multi-tier verification reduce the impact of corrupted handoffs? | **Yes, relative to the rewriting chain verifier.** Placebo-controlled DID 0.080 [0.031, 0.130] (n=265) (`p11_failure_injection_results.md`) |
| RQ2: can disagreement-triggered escalation reduce harmful verification? | **Yes:** damage given a correct executor answer falls by 0.114 [0.062, 0.171] (n=210). The mechanism is selection without rewriting. Disagreement AUROC 0.791 vs 0.607 for the chain verifier (Qwen) |
| RQ3: does adaptive verification outperform matched-budget self-consistency? | **No.** AMTV-sep 0.743 [0.693, 0.793] (n=300) at 3.557 calls vs ASC 0.760 [0.713, 0.807] (n=300) at 2.3 calls (`p11_matched_budget_comparison.md`) |
| RQ4: how does reliability change with location, severity, model and budget? | Lowest chain (B4) success on Qwen is at L2/F2/S2: 0.386 [0.321, 0.456] (n=215), where AMTV reaches 0.688 [0.623, 0.749] (n=215). Mistral is below Qwen for every shared policy. The strong-verifier tier becomes affordable only at a budget of ≥ 3 extra calls; its paired effect over a third sample is -0.003 [-0.033, 0.027] (n=300) (Qwen). (`p11_failure_injection_results.md`, `p11_budget_analysis.md`) |
| RQ5: can observable runtime signals support reliable recovery decisions? | **Partly.** Disagreement is a strong error *detector*. *Choosing* between disagreeing candidates stays weak, and the learned selector did not beat the fixed rule (`p11_controller_feasibility.md`) |

## 3. Frozen choices (dev only, before eval)

| Model | SV variant | dev one-correct accuracy (SV1 / SV2 / SV3) | light rule | τ | ASC k_max |
|---|---|---|---:|---:|---:|
| mistral | SV1 | 0.625 / 0.438 / 0.616 | 0.438 | 0.0 | 5 |
| qwen | SV3 | 0.639 / 0.639 / 0.656 | 0.443 | 0.0 | 5 |

## 4. Timeline and resources

- **Window:** 6:12 PM to 4:12 AM ET.
- **Nodes:** gpu-node-1 (Qwen, vLLM 0.17.1) and gpu-node-2 (Mistral, vLLM 0.34.0); existing servers only, with no infrastructure changes.
- **Model calls:** 30,174 of 40,000. Pilot calls: 516 of 4,000.
- **Spend:** $0 cloud, 0 downloads.

| Step | Node | End (ET) | Calls | Traffic |
|---|---|---|---:|---|
| p11_qwen_single | node1 | 6:41 PM | 2500 | True |
| p11_mistral_single | node2 | 6:47 PM | 2500 | True |
| p11_qwen_chain | node1 | 6:52 PM | 1500 | True |
| p11_qwen_strong_single | node1 | 6:56 PM | 500 | True |
| b5_qwen | node1 | 7:00 PM | 500 | explained |
| p11_mistral_chain | node2 | 7:04 PM | 1497 | True |
| cmd_6bf989bf (records + sv_qwen_on_qwen) | node1 | 7:05 PM | 1952 | True |
| cmd_f71074cf (inject inj_qwen_pilot) | node1 | 7:07 PM | 437 | True |
| b5_mistral | node2 | 7:10 PM | 498 | True |
| cmd_50af82d8 (inject inj_qwen_eval) | node1 | 7:21 PM | 3389 | True |
| sv_qwen_on_mistral | node1 | 7:25 PM | 714 | True |
| sv_mistral_on_mistral | node2 | 7:29 PM | 4960 | True |
| cmd_b7efa8de inj_mistral_eval | node2 | — | 0 | — |
| p11_pilot_live | node1 | 7:33 PM | 65 | True |
| sv_inj_qwen | node1 | 7:38 PM | 1652 | True |
| sv_l3_qwen | node1 | 7:39 PM | 380 | True |
| inj_mistral_eval | node2 | 7:54 PM | 3232 | True |
| sv_inj_mistral | node2 | 8:13 PM | 2960 | True |
| sv_l3_mistral | node2 | 8:19 PM | 924 | True |

## 5. Integrity (G11)

See `docs/p11_g11_report.md`. In brief:
- **Audits:** experiment and injection audits ok: True. Positive traffic residuals: 0. Unclean sessions: 1, explained in D-065.
- **Historical artefacts unchanged:** P6 37/37, P7 9/9, P8 13/13, P10 54/54; digests 13/13; tags intact: True; no historical diff: True.
- **Regression and lint:** tests 324 passed in 13.47s; lint clean.
- **Analysis:** the rerun is byte-identical: True.
- **Paper:** the section is machine-checked: True.

## 6. Deviations

D-065 to D-070 in `docs/decisions.md`:
- D-065: traffic residual −1 explained.
- D-066: per-model, write-once freeze.
- D-067: Mistral injection structural subset.
- D-068: live pilot attempts.
- D-069: descriptive analysis additions after debug runs.
- D-070: large derived files not committed.

In addition, Mistral SV2 is non-functional under the frozen single-token request. It is reported and was not patched.

## 7. Deliverables

- **Protocol, design and literature:** `docs/p11_protocol.md`, `docs/p11_reference_architecture.md`, `docs/p11_literature_review.md`.
- **Block reports:** `docs/p11_light_verifier_report.md`, `docs/p11_strong_verifier_report.md`, `docs/p11_pilot_report.md`, `docs/p11_failure_injection_results.md`, `docs/p11_matched_budget_comparison.md`, `docs/p11_budget_analysis.md`, `docs/p11_controller_feasibility.md`.
- **Gate and follow-up:** `docs/p11_g11_report.md`, `docs/p11_novelty_update.md`, `docs/p11_rl_followup_proposal.md` (design only).
- **Paper:** `paper/multiagentfail_draft.md` (§11c and an abstract paragraph, machine-rendered; the title stays provisional), `docs/paper_contributions.md` updated.
- **Figures:** 14 in `paper/figures/p11/` with `tables_p11.md` and `values_p11.json`.
- **Code:** `src/multiagentfailbench/amtv/`; scripts `scripts/p11_*.py` and `scripts/p11_finalize.sh`; tests `tests/unit/test_amtv*.py`.
- **Checksums:** `results/tables/p11/p11_checksums.sha256` and `p11_figure_checksums.sha256`.

## 8. Limitations and next steps

- **Scope:** two 7B models on different vLLM versions; same-size strong verifiers; two short-answer datasets.
- **Fault locations:** L4 is a simulation only, and L5 was not applicable.
- **Readiness:** AMTV is a research reference, not production-ready.
- **Next step:** a constrained contextual bandit for *whether to buy* verification, evaluated against ASC (`docs/p11_rl_followup_proposal.md`; design only, with no compute requested).
- **Stop:** P11 is complete. No further phase is authorized. Nothing was pushed.

