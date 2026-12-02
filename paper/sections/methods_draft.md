<!-- Results-independent sections, drafted during P7 execution (before any P7 outcome was inspected).
     Assembled into paper/multiagentfail_draft.md in P9-B05. -->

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
