# Placebo-Controlled Fault Injection in a Multi-Role LLM Workflow: Corrupted Handoffs, Harmful Verification, and the Limits of Selective Recovery

*Working draft, 2026-12-03 (P11 added; Section 11c). The title is provisional; the working title "MultiAgent-Fail: Placebo-Controlled Reliability Evaluation and Selective Recovery in Multi-Agent LLM Workflows" was revised to match the findings.*

## Abstract

We study how a factual error in one inter-agent message affects a homogeneous planner→executor→verifier workflow built on a single 7B model (Qwen2.5-7B-Instruct), on GSM8K and HotpotQA. Each fault is a deterministic, reference-validated corruption of a typed message field. We compare it, within the same frozen source run, with a **meaning-preserving placebo** perturbation of the same message, and report the identity replay alongside.

In a locally preregistered confirmatory study (600 clean runs; 10,019 counterfactual branches; 17,677 model calls), a validated factual corruption lowered final success relative to the matched placebo by:
- **15.7 points [11.2, 20.2]** at the executor→verifier handoff;
- **7.0 points [3.1, 10.9]** at the planner→executor handoff.

Both effects are Holm-significant. Deleting required plan facts had no detectable effect when the executor also saw the full task (−2.3 [−6.5, 1.9]). The same deletion cost 24.8 points when it saw only the question: an interaction of 26.6 [19.3, 34.1]. Restricting the context had no clean cost.

Two measurement findings:
- Seed-matched identity replay reproduced outcomes in ≥ 98.5% of cases, whereas meaning-preserving placebos flipped 11–18% of outcomes, symmetrically.
- The rewriting verifier turned 22.7% of correct clean candidates into wrong answers, and 46.8% when one supporting value in the reasoning had been corrupted.

In exploratory follow-ups on a disjoint task split:
- single-agent baselines outperformed every multi-role configuration;
- detection-only and probability-scored verifiers did not improve accuracy;
- a risk-aware selective recovery controller achieved a small net gain (+6.0 points [2.0, 10.0] at two extra calls), mainly by declining to act, but remained below simply removing the verifier;
- whether a recovery action would damage a correct answer was not predictable from runtime signals (AUROC ≈ 0.5).

In a cross-model replication with Mistral-7B-Instruct-v0.3, run under the same frozen protocol, both primary effects replicate (executor→verifier .109 [.073, .147]; planner→executor .122 [.086, .158]), as does the context interaction (.125). Verifier harm turned out to be prompt-specific: a stricter verifier prompt made the verifier net-neutral (−.010 [−.060, .040]) but not beneficial. A selective-recovery pilot on new tasks beat removing the verifier by +.060 [.020, .100] at two extra calls, mostly by using an independent same-model resample. We release the protocol, frozen manifests and analysis code.

<!-- P11-ABSTRACT-BEGIN -->
In a separate, locally preregistered extension (P11; new disjoint split; thresholds frozen on 200 dev tasks before 300 eval tasks), we tested an adaptive multi-tier verification design (AMTV). An independent same-model resample triggers a non-rewriting, order-counterbalanced pairwise judge only on disagreement, and the controller only ever selects an existing candidate. AMTV did **not** outperform adaptive self-consistency (H11-1: −.017 [−.047, .010]; ASC was also cheaper). It reduced damage to correct executor answers relative to the rewriting verifier (H11-2: .114 [.062, .171]). It was more robust to injected handoff faults (placebo-controlled difference-in-differences .080 [.031, .130]). The judge tier itself added no detectable accuracy over a third sample for either model.
<!-- P11-ABSTRACT-END -->

<!-- P12-ABSTRACT-BEGIN -->
A follow-up (P12) asked whether that negative finding is specific to 7B verifiers. Five substantially larger verifier backbones served through Amazon Bedrock (Gemma 3 27B, Qwen3-32B, gpt-oss-120b, Mistral Large 3, DeepSeek V3.2) re-judged the identical frozen P11 candidate pairs with the frozen P11 prompts. They picked the correct candidate more often than the 7B verifiers (.792–.854 vs .604–.625 on one-correct pairs; +.167–.229, not significant after Holm correction). End to end, however, AMTV with the dev-selected strong verifier (gpt-oss-120b) reached .773 [.723, .820], still not significantly better than adaptive self-consistency (.760 [.713, .807]; difference .013 [−.017, .043]). Spending the same provider budget on generation was at least as good: gpt-oss-120b answering directly reached .797 [.750, .843] at one call, and its own adaptive self-consistency .810 [.763, .853]. Larger verifiers lowered placebo-controlled fault damage within AMTV (.049 [.017, .084] for the 7B verifier vs .011–.021), but the frozen contrast was not significant after Holm correction. These are capability comparisons across model families, not a parameter-count scaling law.
<!-- P12-ABSTRACT-END -->

## 1. Introduction

Multi-agent LLM workflows pass intermediate results between role-specialised agents. Observational studies catalogue how such systems fail (MAST), and controlled studies show that corrupted or partial messages degrade downstream performance (arXiv:2610.15459, 2609.36855, AgentChaos, ErrPropBench). Two measurement questions remain under-specified:

1. **What is the right reference arm for a fault effect?** Once a message is perturbed, the downstream sample is re-drawn. A difference between a faulted branch and an identity replay therefore mixes the *semantic* content of the fault with the *generic* effect of perturbing the input.
2. **What does verification and recovery buy, and at what cost?** Verifiers and recovery steps can repair errors, but they can also damage correct answers (SCoRe, DISC, SeVRA).

We address both in a controlled, locally preregistered study of a single, homogeneous three-role chain. Our contributions are deliberately scoped (`docs/paper_contributions.md`):

- **(C1) A placebo-controlled counterfactual protocol** for inter-agent faults. It combines deterministic, type-matched, reference-validated corruption with invalid-candidate accounting; identity, placebo and fault branches from the same frozen source; and paired task-level inference. The paired design and the statistical machinery are established; the placebo reference arm and per-branch semantic validation are what we add.
- **(C2) Confirmatory estimates** of semantic fault effects at two handoffs of one chain (H1, H2), and a pre-registered test showing that context redundancy masks information loss.
- **(C3) Measurement findings:** identity replay understates perturbation noise by roughly an order of magnitude; the noise is symmetric here, so it did not bias the estimates.
- **(C4) Exploratory evidence on the verifier as a failure channel,** and on the limits of selective recovery under call budgets. This includes negative results for alternative verifiers, multi-role topologies and damage prediction.

We make no claim of being first. We did not observe autonomous or heterogeneous agents, other model families (cross-model validation was blocked), or long-horizon tool use.



## 3. Related Work

**Observational failure analysis.** MAST catalogues 14 failure modes from 1,600+ annotated traces across seven multi-agent frameworks (Cemri et al., arXiv:2503.13657). Who&When studies failure attribution, and recent observational work maps communication failures in multi-round debate (Pitre et al., arXiv:2610.32060). These studies describe naturally occurring failures; they do not estimate the causal effect of a controlled fault.

**Controlled fault injection in multi-agent systems.** Several systems inject faults at message or transport boundaries:
- AgentChaos (ASE '26) and MAS-FIRE: programmatic injection across frameworks.
- ErrPropBench-10: LLM-generated fact and hallucination perturbations, with propagation modelled node by node.
- Zhou et al. (arXiv:2610.15459): semantic corruption, partial evidence and timeouts at the boundaries of a planner→worker→verifier→decision pipeline. They pair faulted runs with matched clean runs and analyse them with task-clustered bootstrap, sign-flip tests and Holm correction.
- Gong et al. (arXiv:2609.36855): LLM-rewritten minimal edits of an upstream message override correct downstream answers on HotpotQA and other tasks.

We adopt this paired design and statistical machinery and do not claim it. We differ in the reference arm and the corruption procedure. Our primary contrast is against a **meaning-preserving placebo** perturbation of the same message, rather than against an identity replay. Corruptions are **deterministic, type-matched and validated against the reference** for every branch.

**Replay fidelity and validity of injection evidence.** Counterfactual replay is established for attribution (Causal Agent Replay, AgenTracer, ReplayRCA, minimal repair families, arXiv:2608.29228). Replay fidelity and the evidential validity of fault tests need explicit controls (arXiv:2611.05650, 2611.11216; SSCBench, arXiv:2610.11514). Redundancy confounds removal-based attribution (arXiv:2607.18255). Our identity-replay and placebo branches, and our context-restriction intervention, address these two concerns.

**Prompt-format sensitivity.** LLM outputs are sensitive to meaning-preserving formatting (Sclar et al., ICLR 2024). We use this known sensitivity as a measurement *control*: whitespace-only perturbations of the inter-agent message estimate the perturbation noise floor against which semantic faults are compared.

**Unreliable verification and harmful self-correction.** Intrinsic self-correction often fails to help. Correction can turn correct answers wrong (SCoRe reports Δc→i, arXiv:2409.12917; DISC, arXiv:2606.21724), and detection does not imply correction (arXiv:2605.27559). LLM-as-a-Verifier (arXiv:2607.05391) provides continuous scores from score-token probabilities. We reuse a probability-based score as one verifier arm and make no novelty claim for it.

**Budget-aware verification and recovery.**
- **Single agent:** SeVRA (arXiv:2606.19808) evaluates selective verification under token caps, reports harmful flips, and recommends comparing against a tuned initial budget. AVA (TMLR 2026) allocates compute across search and verification under budgets.
- **Cost-aware routing and orchestration:** contextual bandits and RL (Router-R1, the Puppeteer orchestrator, CB-Orchestrator).

We study a narrower question: single-step recovery decisions after a multi-role chain has produced a verified answer, with every action's outcome logged and damage to correct answers counted.

**Weak-to-strong escalation and adaptive sampling (P11).** Several established methods route answers between verification tiers:
- AutoMix: escalation after self-verification [ABS: arXiv:2310.12963].
- Cheap-Check: weak vs strong verification with two-threshold accept/defer policies [ABS: arXiv:2602.17633].
- Adaptive self-consistency with early stopping.

P11's adaptive multi-tier design combines these established parts and claims no novelty for any of them. What P11 adds is narrow: a matched-budget comparison against adaptive self-consistency that counts damage to correct answers, evaluated under placebo-controlled system-level faults.

## 4. Problem Formulation

A task `x` with hidden reference `y*` is solved by a chain of role-specialised agents: planner P, executor E, verifier V. All roles use the same base model, so this is a homogeneous multi-role workflow, not a set of autonomous heterogeneous agents.
- P emits a typed plan message `m₁` (facts, subtasks, assumptions).
- E emits a typed candidate `m₂` (reasoning, intermediate results, answer).
- V emits a verdict (accept / revise with an answer / reject).

The handoffs are **L1** (P→E) and **L2** (E→V).

**Counterfactual branches.** For a frozen clean source run `s` with seed `ω`, a branch replays `s` verbatim up to edge `L`, delivers a transformed message `T(m_L)`, and re-executes the downstream agents with the same seed `ω`. The transforms are:
- identity `T = id`;
- placebo `T = P` (whitespace-only, meaning-preserving; validated by whitespace-collapse equality and a hash change);
- fault `T = F`: F1 information loss or F2 factual corruption, with reference-validated semantic change.

The outcome `Y(T) ∈ {0, 1}` is final-answer success under the unchanged evaluators.

**Estimands.** For location `L`, the primary semantic-fault effect is

  Δ_L = E_t [ E_{s∈t} ( Ȳ_s(P) − Y_s(F2) ) ],

where Ȳ_s(P) is the mean over the placebo variants of source `s`, and the inner expectation runs over the task's applicable (repetition, severity) pairs. Tasks are weighted equally. We report **clean − fault** and **clean − placebo** separately and never subtract placebo disagreement rates.

**Context mechanism.** For F1 at L1:

  I = (C10 − C11) − (C00 − C01),

with full (C0·) vs restricted (C1·) executor context and identity (·0) vs F1 (·1) delivery. The clean restriction cost C00 − C10 is reported separately.

**Recovery.** After the chain returns its final answer F, a controller observes signals `z` (verifier decision, detection-only confidence, logprob P(correct), message statistics; never references or fault labels). It chooses an action:

| Action | Extra calls |
|---|---:|
| KEEP | 0 |
| REVERIFY | 1 |
| RETRY_EXECUTOR | 2 |
| REPLAN | 3 |
| STOP | 0 |

The choice is subject to an additional call budget B. We log the outcome of every action for every state, so the value of any single-step policy is estimated without importance weighting. Recovery gain (wrong → correct) and recovery-induced damage (correct → wrong) are reported separately.

## 5–6. Benchmark and Controlled Counterfactual Injection

- **Tasks:** GSM8K (test) and HotpotQA (distractor, validation). Both are pinned by revision and sha256, and sampled outcome-independently (seed 42). HumanEval contributes to the clean baselines only: code F1/F2 lacked an independent semantic validator.
- **Model and serving:** Qwen2.5-7B-Instruct (revision a09a3545…), served by vLLM 0.17.1 (float16, `max_model_len` 4096). Sampling: T = 0.7, top-p 0.8, top-k 20, repetition penalty 1.05, max 768 tokens. Outputs are server-enforced JSON schemas, with qualified v1 prompts.
- **Operators** (protocol v2):
  - **F2:** corrupts one (S1) or two (S2) plan facts at L1. At L2 it corrupts one non-answer value (S1) or the answer itself (S2).
    - Numbers move by ±max(1, round(.25·|v|)). Years move ±1–10.
    - Entities are replaced by a type-matched, non-supporting context title.
    - Each candidate mutation is accepted only if a reference-based validator confirms the change is semantically false. For math, the reference calculation chain is recomputed.
  - **F1:** deletes required facts or derivation steps. It is validated by the absence of the required unit.
  - **Selection:** candidates are tried in seed order. The first valid one is used, and invalid candidates are counted.
- **Isolation:** agents never see labels. Only evaluator-side code reads references, and this is enforced by test.
- **Integrity:** every branch records lineage and hashes.

## 7. Placebo-Controlled Reliability Evaluation

**Why identity replay is not enough.** With seed-matched replay, an identity branch reproduces the source almost exactly (P5 development pilot: 36/36 success agreement). Any change to the delivered message, even a meaning-preserving one, re-samples the downstream generation and changes correctness in a non-trivial fraction of branches.

**What this means for a fault effect.** A fault effect measured against identity replay therefore mixes two things: the semantic content of the corruption, and the generic perturbation of the downstream sample. The placebo arm absorbs the second.

**Placebo variants:**
- **P0a:** a double space after punctuation.
- **P0b:** a trailing space.
- **P0c:** one extra space at a seeded word boundary.
- **P8 exploratory addition, P0d:** a line break after sentence punctuation.

JSON key-order or indentation placebos are **not applicable**: messages are canonicalised before agents see them.



## 8. Experimental Setup

**Confirmatory study (P7, preregistered locally as `main-study-v1`).**
- **Tasks:** 200 tasks (100 GSM8K, 100 HotpotQA) × 3 clean source runs (B3 chain) = 600 sources.
- **Branch grid per source:**

  | Location / context | Cells |
  |---|---|
  | L1, full | identity, P0a/b/c, F1-S1/S2, F2-S1/S2 |
  | L1, restricted | identity, P0a, F1-S1/S2 |
  | L2 | identity, P0a/b/c, F1-S1/S2, F2-S1/S2 |

- **Execution:** 12,000 branches were planned. 10,019 were executable after deterministic applicability and semantic validation; 7,820 invalid candidate mutations were rejected before execution.
- **Calls:** 17,677 in total (600 source runs, 1,800 calls; 10,019 branches, 15,877 calls). 0 outcomes were unscored.
- **Server traffic:** the counter delta equalled our own call count in every session.
- **Analysis:** the frozen plan (§4) uses a task-level sign-flip test (100,000 draws) and a task bootstrap (B = 10,000), with Holm correction over H1 and H2.

## 9. Confirmatory Results

**Table 1. Primary results (P7, confirmatory).** Positive = success lower under the F2 fault.

| | placebo − fault | identity − fault | identity − placebo | Tasks | Holm p |
|---|---|---|---|---:|---:|
| **H1** executor→verifier (L2) | **.157 [.112, .202]** | .150 [.102, .198] | −.007 [−.031, .016] | 182 | 2.0e-5 |
| **H2** planner→executor (L1) | **.070 [.031, .109]** | .067 [.022, .113] | −.007 [−.031, .018] | 164 | 6.6e-4 |

**Both pre-registered hypotheses are supported.** A validated factual corruption of an inter-agent message lowers chain success relative to a meaning-preserving perturbation of the same message:
- by 15.7 points at the executor→verifier handoff;
- by 7.0 points at the planner→executor handoff.

The effects are concentrated in GSM8K:

| Handoff | GSM8K | HotpotQA |
|---|---:|---:|
| L2 | .259 | .032 |
| L1 | .113 | .018 |

These per-domain point estimates are descriptive (no domain-level test was pre-registered).

On sources whose identity branch succeeded, the effects are larger: .306 at L2 and .176 at L1.

**The placebo reference.**
- Whitespace-only perturbations changed correctness in 13.3% [11.5, 15.1] of placebo branches.
- They changed the answer key in 27% (1,137/4,190).
- Yet their net effect on success was zero (identity − placebo ≈ −.007 at both handoffs).

In this study, therefore, the placebo-referenced and identity-referenced fault effects nearly coincide (.157 vs .150; .070 vs .067). The placebo mainly establishes how much outcome churn any message perturbation induces, rather than shifting the estimates.

**Information loss and context redundancy (key secondary, Table 2).**
- Deleting required plan facts (F1) had **no detectable effect** when the executor also saw the full task: −.023 [−.065, .019].
- It lowered success by .248 [.180, .315] when the executor saw only the question.
- The interaction was .266 [.193, .341].
- Restricting the executor's view by itself cost nothing on clean runs: .000 [−.038, .040].

Information loss at a handoff is therefore masked when the receiver has redundant access to the task. This sensitivity difference does not make the restricted system a better measurement.

**Propagation.**
- Among F2 branches, the injected value or entity reappears downstream ("reproduced") in 448/847 branches at L2 and 411/794 at L1.
- Annotation coverage is .978 and .970.
- Verifier-induced degradation without a fault signature is rare (29 and 10 branches).
- Text-signature evidence can miss paraphrased propagation. "No observable propagation" is not evidence of no propagation.

**The verifier as a failure channel.**
- On clean (identity) branches, the rewriting verifier turned 22.7% of correct candidates wrong. It repaired 21 of 213 incorrect candidates.
- When one supporting value in the executor's reasoning was corrupted but the answer was still right (F2-L2-S1), it rewrote 130 of 278 correct answers to wrong ones (.468).
- When the answer itself was corrupted (S2), it repaired 167 of 427 (.39).

## 10. Verifier Reliability Analysis (exploratory)

These analyses use a disjoint split of 200 GSM8K and HotpotQA tasks: 100 development tasks for tuning, and 100 evaluation tasks scored once. They also include descriptive re-analyses of P7 data, labelled as such.

**Mechanisms.** On natural (non-injected) errors, the rewriting verifier:
- damaged 22.6% [17.3, 28.1] of correct candidates;
- repaired 15.4% [9.2, 22.7] of incorrect ones;
- revised 43.0% of correct candidates.

Its failures differ by domain:
- **GSM8K:** mainly correction failure and over-revision (miss rate .21; unnecessary revision .55).
- **HotpotQA:** mainly detection failure (miss rate .58).

**Alternative architectures** (evaluation split, Table 3; all arms on the same frozen executor candidates):

| Arm | Accuracy | Calls |
|---|---:|---:|
| No verifier | **.655** | 2 |
| Rewriting verifier | .540 | 3 |
| Selective revision (rewrite only when the probability-based score < τ, τ tuned on dev) | .620 | 3.24 |

- Detection-only (prompted confidence) and probability-based (first-token Yes/No) scores detected wrong candidates only weakly: AUROC .558 and .637.
- Both were over-confident: ECE .321 and .345.
- We distinguish prompted confidence from probability-based scoring, and claim no novelty for the latter (cf. LLM-as-a-Verifier).

## 11. Topology and Selective Recovery (exploratory)

**Topology** (Table 4; same model and prompts):

| Configuration | Accuracy | Calls |
|---|---:|---:|
| Single agent | .725 | 1 |
| Self-consistency over three samples | .750 | 3 |
| Planner + executor | .655 | 2 |
| Single + verifier | .595 | 2 |
| Planner + executor + verifier | .540 | 3 |
| Strong single prompt (plan, solve, check in one response) | .650 | 1 |

At matched calls, the three-role chain trailed self-consistency by 21.0 points [14.5, 28.5]. We do not generalize beyond this model and prompt family. The multi-role prompts were format-qualified, not accuracy-optimised.

**Selective recovery** (Table 5, Figure 9). After the chain returns, a controller chooses among KEEP, REVERIFY (+1 call), RETRY_EXECUTOR (+2), REPLAN (+3) and STOP. Every action was executed from every one of 400 states, so single-step policies are evaluated without importance weighting.
- **Always-act policies** damaged 19–23% of correct answers and had net gains with CIs including zero.
- **A logistic risk model** (trained on development states only) picked an action when predicted success exceeded KEEP's by a dev-tuned margin. It gained **+6.0 points [2.0, 10.0]** at budget 2, with 2.8% degradation, acting on about a quarter of states.
- **The oracle bound** was .775, so much of the loss is recoverable in principle.
- **Predicting damage was not possible** with our features: AUROC .43–.62 across actions and models. Predicting whether the current answer is wrong reached AUROC .76.
- **No recovery policy reached the .655 of simply omitting the verifier,** an option outside the controller's action set here.

## 11b. Cross-Model Replication, Heterogeneous Verification and Prompt Robustness (P10)

**Cross-model replication.** We re-ran the frozen confirmatory study with only the model replaced: Mistral-7B-Instruct-v0.3 on a second node, with the same tasks, prompts, seeds, protocol and analysis plan (9,442 branches; 14,769 calls). Both primary hypotheses replicate under the frozen decision rule (Table 7):
- **H1:** placebo − fault .109 [.073, .147].
- **H2:** placebo − fault .122 [.086, .158].
- **Context-redundancy interaction:** .125 [.038, .211]. This is about half its size on Qwen (difference .155 [.035, .272]).

Three descriptive patterns did **not** replicate:
- **Location ordering.** Mistral's L1 effect is at least as large as its L2 effect. Corrupting a non-answer value at L2 has no detectable effect on Mistral: .037 [−.002, .076].
- **Domain pattern.** Mistral's effects are larger in HotpotQA than in GSM8K.
- **Placebo churn.** It is higher on Mistral (.177 vs .133), though still symmetric.

The two nodes run different vLLM versions, which is a confound for any cross-model difference.

**Heterogeneous verification** (P8 tasks; identical frozen candidates; Table 8). Verifier effects relative to no verifier:

| Configuration | Verifier effect [95% CI] |
|---|---|
| Qwen → Qwen | −.115 [−.185, −.050] |
| Qwen → Mistral verifier | −.320 [−.395, −.245] |
| Mistral → Mistral | −.145 [−.215, −.080] |
| Mistral → Qwen verifier | +.055 [−.005, .115] |

Verification helped only when the checker was the stronger model, and even then the chain stayed far below the stronger model alone.

Agreement must be read against the other party's reliability:
- **Weak model checked by a strong one:** when a strong independent solver agrees with a weak model's answer, that answer is usually right (AUROC .890).
- **Strong model checked by a weak one:** a weak solver's agreement says little (.578).

Candidate-conditioned acceptance was a weaker signal than independent solving, and showed mild anchoring: 22.6% of wrong candidates were accepted, against 15.3% independently reproduced.

**Prompt robustness** (Table 9). A verifier prompt that requires restating the exact question and quoting evidence before revising cut harmful revision from .203 to .102. It moved the verifier effect from −.095 [−.145, −.045] to −.010 [−.060, .040]: net-neutral, not net-positive. Strengthening the planner and executor prompts did not remove the harm (−.075). The size of verifier-induced degradation is therefore largely **prompt-specific**. No multi-role arm beat the plain single agent (.665).

**Selective recovery pilot** (new tasks; Table 10; Figure 14). When executor and verifier disagree, the executor is usually right (33 vs 10 cases). Only agreement with an independent **same-model resample** discriminated which answer was right (AUROC .85). At two extra calls, a selector fitted on development tasks over {executor, verifier, resample} beat removing the verifier by **+.060 [.020, .100]**, damaging 3.1% of correct executor answers.
- **Most of the gain comes from the resample:** a post-hoc ablation without the verifier gave +.035 [−.025, .090].
- **At one extra call, no policy beat removing the verifier.**
- **Generating new answers was harmful:** retry −.085, replan −.100, reverify −.045.

We found no evidence of a sequential decision problem that would justify RL. The problem is single-step answer selection with a cost on gathering evidence (`docs/p10_rl_feasibility.md`).

<!-- P11-SECTION-BEGIN -->
## 11c. Adaptive Multi-Tier Verification under Matched Budgets and System-Level Faults (P11)

**Design.** P11 is a new protocol (`docs/p11_protocol.md`) on a new split, disjoint from all earlier tasks: 200 dev and 300 eval tasks, half GSM8K and half HotpotQA. It is not part of the P7 confirmatory study. The reference architecture works as follows:
1. Candidate A from the planner→executor chain.
2. An independent same-model resample B, which never sees A.
3. On answer-key disagreement, a **non-rewriting** pairwise strong verifier (SV), judged in both orders. Variants: discrete (SV1); score-token expectation in the style of LLM-as-a-Verifier (SV2); four-criterion (SV3).
4. A third sample with majority vote if the SV is unresolved.
5. A deterministic controller that can only select an existing candidate or abstain, under hard call budgets.

Before any eval analysis, the SV variant, τ and the ASC k_max were frozen per model on dev: Qwen SV3, Mistral SV1, k_max 5. All policies are replayed through the same controller on identical logged candidate pools with exact costs. A live pilot on 40 dev tasks reproduced the replayed decisions exactly, and its calls reconciled with the server counters.

**Light verification.** Disagreement with an independent resample detected a wrong executor answer with AUROC .791 on Qwen and .725 on Mistral. The chain's own verifier decision reached .607 and .574. Agreement is not correctness: 29 of 300 Qwen tasks agreed on a wrong answer.

**Primary results** (Qwen, p11_eval, n = 300; Holm over three):

| Hypothesis | Estimate [95% CI] | Holm p | Supported |
|---|---|---:|---|
| H11-1: AMTV-sep − ASC (accuracy) | −.017 [−.047, .010] | .361 | no |
| H11-2: damage under B4 − damage under AMTV, given A correct | .114 [.062, .171] | <.001 | yes |
| H11-3: placebo-controlled F2 effect, B4 − AMTV (DID) | .080 [.031, .130] | .004 | yes |

- **Accuracy and cost.** AMTV-sep reached .743 [.693, .793] at 3.557 mean calls. ASC reached .760 [.713, .807] at 2.3 calls.
- **Damage and robustness.** AMTV avoided most of the rewriting verifier's damage, and it degraded less under injected faults.
- **Exploratory, uncorrected:**
  - The SV tier added no detectable accuracy over a plain third sample: −.003 [−.033, .027] on Qwen, .000 [−.027, .027] on Mistral.
  - AMTV beat the original chain by .130 [.083, .177] (Qwen) and .150 [.097, .203] (Mistral).
  - AMTV beat the executor alone by .043 [.007, .080] (Qwen).
  - For every AMTV configuration and both models, some self-consistency configuration (single, fixed or adaptive) reached at least the same accuracy at no more calls.

**Fault injection.** The P7 operators were applied at L1 (plan) and L2 (candidate) of the P11 chains. AMTV consumes the delivered faulted candidate together with clean independent resamples. The placebo-controlled F2 success drop was .047 [−.009, .102] for the chain vs .013 [−.015, .040] for AMTV at L1, and .180 [.121, .236] vs .065 [.035, .096] at L2. Two further locations were tested:
- **L3:** a mutated copy shown only to the SV, with the preserved original still selectable. Faulted − clean SV-decision success on the same tasks: L3/F2/S1: −.018 [−.105, .070]; L3/F2/S2: .000 [−.096, .096]; L3/P0/S0: .025 [.000, .062].
- **L4:** a control-plane *simulation* that flips each resolved SV decision. It lowered SV-resolved success from .395 [.276, .500] to .197 [.105, .289]. This is an artificial channel fault, not a model failure.

**Strong-verifier caveats.**
- Every functional SV variant showed position preference in single orders (a first-position or score bias) and a non-zero dev rate of harmful selection.
- Under the frozen single-token request, Mistral's first token is a bare space, so SV2 resolved 0 of 620 judgements. We report this rather than patch it after the fact.
- **Live pilot** (40 dev tasks, descriptive): .750 vs .700 for the executor alone.

**Reading.** In this setting, the useful part of multi-tier verification is the cheapest one: an independent resample plus a vote. A same-size pairwise judge added no detectable accuracy beyond it. The benefit of AMTV over the chain comes from **not rewriting**, not from better judging.
<!-- P11-SECTION-END -->

<!-- P12-SECTION-BEGIN -->
## 11d. Stronger-Verifier Follow-Up (P12)

**Question and design.** P11 found that a same-size (7B) strong-verifier tier added no accuracy over a third sample, and that AMTV did not beat adaptive self-consistency (ASC). P12 tests whether this changes with more capable verifiers.
- **Design:** a follow-up on the **same** 300 P11 eval tasks and frozen Qwen2.5-7B candidate pools; it is not a new sample. Five Bedrock models (Converse API, us-east-1) and a local Mistral-7B judged the identical 'sep' disagreement pairs (62 dev, 81 eval) in both candidate orders, with the frozen P11 SV1/SV3 prompts. The P11 controller was replayed unchanged; only the verifier backend was swapped.
- **Freeze:** the protocol was frozen before the first Bedrock call. Per-model variant and the primary strong verifier were then chosen on dev only (write-once; gpt-oss-120b, SV1). SV2 was excluded because Converse exposes no token log-probabilities.
- **Generation baselines:** the three strong models also answered every eval task three times, giving direct answering (sample 1) and their own ASC/majority voting.

**Verifier capability.**
- Selection accuracy on one-correct eval pairs (n = 48): Bedrock verifiers .792–.854; local 7B verifiers .604–.625.
- Paired against the local Qwen2.5-7B verifier (H12-1): +.167–.229. 4/5 contrasts have unadjusted p < .05; none survives Holm correction over five (smallest adjusted p = .063).
- The larger verifiers resolved fewer pairs: they abstained or split across orders more often (resolved rate .593–.741 vs .938). Their harmful-selection rates were .062–.146 vs .312 for the local Qwen verifier (Table P12-1).

**End to end (n = 300; frozen primaries, Holm over four).**
- AMTV with any Bedrock verifier: .763–.777, at .00017–.00050 Bedrock $ per task. AMTV with the local 7B verifier: .743 [.693, .793]. ASC: .760 [.713, .807].
- H12-2 (AMTV with gpt-oss-120b − ASC): .013 [−.017, .043], Holm p = .588. **The P11 negative finding persists.**
- H12-3 (− AMTV with the local 7B verifier): .030 [.007, .057], Holm p = .145.
- **Ceiling:** only .27 of tasks escalate, and the oracle over the local pool is .813 [.767, .857]. Even perfect selection has little room to act.

**Verification vs generation.**
- H12-4 (AMTV with gpt-oss-120b − gpt-oss-120b answering directly): −.023 [−.060, .013], Holm p = .588.
- Direct answering reached .797 [.750, .843] at 1 Bedrock call and $0.00065 per task. Its ASC (k_max 3) reached .810 [.763, .853] at 2.07 calls and $0.00135, close to the oracle over the local pool. AMTV with gpt-oss-120b cost $0.00050 per task **plus** 3.09 local 7B calls.
- By the frozen dominance rule (accuracy ≥ and $ ≤), AMTV is not strictly dominated, because direct answering costs slightly more $. But no AMTV configuration is more accurate than spending the provider budget on generation, which also needs no local calls. We therefore do not claim an efficient system improvement.
- **Format confound (D-077):** Mistral Large 3 direct answering was .543 [.483, .597] as run. 226/900 replies were invalid prompt-only JSON, mostly raw newlines inside strings. Under a lenient-parse sensitivity analysis it was .790 [.743, .837].

**Injected faults (B05; 160 outcome-independently sampled tasks; identical faulted pairs).**
- Placebo-controlled damage within AMTV: .049 [.017, .084] with the 7B verifier vs .011–.021 with Bedrock verifiers. The B4 rewriting chain: .148 [.086, .209].
- H12-5 (DID, 7B − gpt-oss-120b): .033 [.001, .064], Holm p = .150.
- **Exploratory:** under final-answer corruption at the executor handoff (L2 F2-S2), AMTV success was .719 [.637, .793] with the 7B verifier and .830–.859 with Bedrock verifiers. This is consistent with a capable judge resisting a corrupted answer better than a same-size one (not a primary test).

**Cost.** All P12 Bedrock work took 9,538 attempts for $6.56, with two of five prices as unverified upper bounds. The matched-pair Mistral-7B baseline used 572 local calls.

**Interpretation.**
- More capable verifiers are better *selectors*, and they are more robust to corrupted answers (descriptive; the frozen contrasts are not Holm-significant).
- In this setting the gain is capped by how rarely the pipeline escalates and by the candidate pool itself.
- The same provider budget buys at least as much accuracy through direct generation.
- The P11 conclusion holds at higher verifier capability: AMTV does not significantly beat adaptive self-consistency, and verification is not the efficient way to spend a stronger model.
<!-- P12-SECTION-END -->

## 12. Discussion

**Placebo controls.**
- In this system, meaning-preserving perturbations re-sampled about 13% of outcomes with no net direction. The placebo- and identity-referenced estimates therefore nearly coincide.
- The placebo arm is still informative. It shows how much churn any message change induces, so identity-replay noise (≈ 1.5%) must not be used as the noise floor for fault effects.
- Where perturbation sensitivity is asymmetric, for example a format that systematically helps or hurts, the two references would diverge. The placebo arm is the safeguard for that case.

**Where faults bite.**
- Corrupting the candidate on its way to the verifier was about twice as damaging as corrupting the plan. This is a descriptive contrast.
- Corruption of the candidate's reasoning also doubled the verifier's tendency to rewrite correct answers.
- Information loss was masked whenever the receiver could re-derive it from the task. Fault studies that withhold context therefore measure a different, more fragile system.

**Verification and recovery.**
- For both 7B models with the v1 verifier prompt, verification was net harmful. A stricter verifier prompt removed most of the harm but added no net benefit. Verification helped only when a stronger model checked a weaker one.
- Selective recovery mostly helps by doing less.
- P11 points the same way. Selecting among independently generated candidates without rewriting removes most verifier damage, but a same-size pairwise judge adds nothing beyond a third sample. Adaptive self-consistency remains the bar to beat (Section 11c).
- The binding problem for budgeted recovery is *predicting damage*, which our runtime signals could not do. This motivates the follow-up (`docs/rl_followup_design.md`): recovery decisions that include reverting the verifier, with explicit damage penalties and broader action coverage.

## 13. Limitations

- **Scope:** two 7B models, one homogeneous three-role chain, and two short-answer domains. The cross-model replication (Mistral) has a serving confound: the nodes run vLLM 0.17.1 vs 0.34.0. Larger or stronger models were not tested.
- **Prompts:** the multi-role and verifier prompts are format-qualified v1 prompts. Strengthened variants were developed on 40 dev tasks over two revisions.
- **Code:** HumanEval was excluded from the fault matrix because there was no independent semantic validator.
- **Fault types:** only F1 and F2 at two handoffs. F3–F5, other topologies and long-horizon tasks were not studied.
- **Measurement:** propagation evidence is text-based (coverage .97–.98) and can miss paraphrased propagation. HotpotQA scoring uses EM.
- **Preregistration:** local, git-committed and checksummed. **Not deposited** with an external registry.
- **Exploratory results** (Sections 10–11) involve many comparisons on 100 evaluation tasks, with single logged draws per action. They are hypothesis-generating.
- **Prompts:** the verifier prompt and the multi-role prompts were qualified for format rather than optimised. Verifier harm may be prompt-specific.
- **P11 scope:**
  - two 7B models on different vLLM versions;
  - strong verifiers at the same model size as the candidates;
  - a single score-token request design for SV2, which failed on Mistral's tokenizer;
  - L4 is a simulation, and L5 was not applicable;
  - AMTV is a research reference implementation, **not** production-ready.
<!-- P12-LIMITATIONS-BEGIN -->
- **P12 scope:**
  - verifiers differ in family, training, provider API and inference settings, so there is no scaling-law claim;
  - the follow-up reuses the P11 eval tasks;
  - no logprobs on Converse, so SV2 was excluded;
  - JSON was prompt-only, with a large format effect on Mistral Large 3 generation (D-077);
  - reasoning tokens differ by model, and one gpt-oss-120b eval verdict and five injection verdicts hit the frozen token cap (D-076);
  - two of five prices are unverified upper bounds, and prices and latency vary over time;
  - root credentials were used by owner decision (D-072).
<!-- P12-LIMITATIONS-END -->

## 14. Conclusion

In a controlled, preregistered study of one multi-role LLM workflow:
- validated factual corruption of a handoff reliably lowered success beyond a meaning-preserving placebo, most at the executor→verifier boundary;
- information loss was masked by context redundancy;
- the verifier itself was a major failure channel;
- selective recovery under small call budgets helped only modestly, and only by avoiding harm.
- adaptive multi-tier verification (P11) beat the rewriting chain but not adaptive self-consistency (Section 11c).
<!-- P12-CONCLUSION-BEGIN -->
- with substantially larger verifiers (P12), selection improved and fault damage fell, but AMTV still did not beat adaptive self-consistency, and direct generation by a strong model was at least as accurate for the same provider budget (Section 11d).
<!-- P12-CONCLUSION-END -->

Measuring perturbation noise with placebos rather than identity replay, and counting recovery-induced damage alongside repairs, are the methodological points we recommend for future multi-agent reliability studies.

## 15. Reproducibility Appendix

See `docs/p9_reproducibility.md`. In short:
- **Frozen confirmatory package:** `data/manifests/main_study_v1.json` with 37-file checksums.
- **Frozen analysis plan and code:** `configs/analysis/main_study_v1_analysis_plan.json` and `experiments/confirmatory.py`.
- **Result tables:** checksummed under `results/tables/p7` and `results/tables/p8`.
- **Figures and tables:** regenerated by `scripts/p9_figures.py`.
- **Paper numbers:** checked by `scripts/p9_verify_paper.py`.
- **Raw traces** (≈ 0.25 GB) are git-ignored and reproducible from the configs. Real-model execution needs a vLLM endpoint serving the pinned model revision.

**Figures** (`paper/figures/`, generated): Fig. 1 architecture; Fig. 2 F2 effects; Fig. 3 F1 × context; Fig. 4 identity vs placebo; Fig. 5 verifier transitions; Fig. 6 verifier-induced degradation; Fig. 7 topology; Fig. 8 accuracy–cost; Fig. 9 selective recovery; Fig. 10 calibration. **Tables** T1–T6: `paper/figures/tables.md`.
