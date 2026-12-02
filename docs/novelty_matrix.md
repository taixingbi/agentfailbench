# Novelty Comparison Matrix — P0

Verification tags are the same as in `literature_review.md`: [FT] full text, [PFT] partial full text, [ABS] abstract, [SR] search snippet.
"—" means not reported in the material read; it does not mean absent from the paper.

## Table 1: Setup

| Work | Task domain | Dataset source | Workflow | Failure types | Injection location |
|---|---|---|---|---|---|
| MAST [SR/REPO] | SW dev, math, general (7 frameworks) | Observational traces (public, CC-BY-4.0) | Framework-native | **Natural**, 14 modes | None (no injection) |
| MultiAgentBench [ABS] | Research, coding, games, etc. | Benchmark scenarios (public, MIT) | Star, chain, tree, graph | None | None |
| AES [FT] | Scientific computing (one integral) | **Synthetic, single task** | Hierarchical planner→workers→aggregator | Controlled: format, logic (numeric scale), tool error | Model HTTP response (proxy); tool output |
| ErrPropBench-10 [FT] | Knowledge QA, multi-hop QA | 3 public QA + 7 LLM-authored domains | Sequential, voting, debate, hierarchical, feedback, mesh | Controlled: Fact, Hallu (+ScFaith, TaskIrr) via LLM injector | Shared input (common) or a single node (localized) |
| MAS-FIRE [PFT] | Code, table QA, web shopping | Public (HumanEval, WikiTQ, WebShop) | MetaGPT, Table-Critic, Camel | Controlled: 15 types | Prompts, agent responses, message routing |
| Huang et al. [ABS] | 4 tasks (code, math, translation, text eval) | Public | 3 structures, 6 systems | Controlled: faulty profiles, message errors | Agent profile; messages |
| Who&When [SR] | General MAS | Observational logs | 127 MAS | Natural | None |
| AgenTracer [ABS] | General MAS | Generated trajectories | MAS (MetaGPT, MaAS) | Programmed faults + counterfactual replay | Agent steps |
| Causal Agent Replay [ABS] | Synthetic SCMs | Synthetic | Single agent (not stated) | do-intervention | Step |
| Hallucination Snowball [ABS] | Finance | FinanceBench | 4-agent chain | Injected hallucination | Stage 1 output |
| Self-Healing Orchestrator [PFT] | Tool use | **Synthetic**, 100 tasks | **Single** orchestrator | Controlled: 7 tool/runtime fault classes | Tool output |
| ReplayRCA [ABS] | Back-office ops | OpsWorld (synthetic env) | Single agent | Calibrated systematic failures | Action substitution |
| **MultiAgentFailBench (proposed)** | Math, code, supplied-context QA | Public: GSM8K, HumanEval, HotpotQA | Chain → star/graph | Controlled F1–F2 (core), F3–F5 extensions, placebo | Typed inter-agent message fields (L1, L2); tool; control flow |

## Table 2: Methodology

| Work | Injection validated? | Propagation measurement | Recovery mechanism | Resource constraint | Baselines | Statistics | Reproducibility |
|---|---|---|---|---|---|---|---|
| MAST | n/a | Final + annotated mode | — | — | — | IAA κ | Traces + judge released |
| MultiAgentBench | n/a | Milestone KPIs | Planning strategies | — | Topology variants | — | Code, MIT |
| AES | Deterministic by construction; no semantic check | **Final** abs. error; trace recorded | **None** (stated out of scope) | Context window only | Clean per-model baseline | **None; n = 1 per cell** | Code, no license |
| ErrPropBench-10 | **No** ("do not assume succeeded") | **Node-level** discrepancy via LLM observer, paired | Restore one node's prompt; single-node RAG | **One-node** repair; token-cost ratios | Single-agent, *not* token-matched | Bootstrap CIs, Spearman, CCC | **No code/data URL** |
| MAS-FIRE | Structural integrity checks only (99%) | Final RS + occurrence/local-recovery triplet | Framework-native | **None** | Fault-free | **Single trial**, none | Data repo, no license |
| Huang et al. | — | Final drop | Challenger, Inspector | — | Clean systems | — | Code, GPL-3.0 |
| Who&When | n/a | Agent/step attribution | — | — | Attribution methods | Accuracy | Code, MIT |
| AgenTracer | Via replay | Attribution | Feedback to MAS | — | LLM attributors | — | — |
| Causal Agent Replay | Synthetic ground truth | Outcome shift per step | — | MC sampling budget | — | CIs | Code (stated) |
| Snowball | — | **Per-stage** Markov | Verification gates | Gate placement (not measured cost) | End-of-pipeline check | — | — |
| Self-Healing | n/a (synthetic) | Task success | Retry, replan, self-heal, etc. | Attempts/latency/cost/depth; **proxy cost, simulated latency** | Retry, replan, ReAct-style; **matched attempts** | **No CIs** (summary) | Code, MIT |
| ReplayRCA | **Paired placebo** | Continuation success | One corrective action | One intervention | 13 models | p-values | — |
| **MultiAgentFailBench (proposed)** | **Structural + semantic + manual audit; placebo** | Final + **fault-signature propagation** + clean-replay noise floor | R0–R4 + risk-based | **Hard call / output-token / latency budgets, measured on vLLM** | B0–B3 incl. **matched-budget single agent**; equal-budget policies; oracle bound | Task-clustered bootstrap, McNemar / mixed effects, Holm | Manifests, checksums, code |

## Candidate gaps (plan §5.3) vs evidence

| Candidate gap | Closest prior | Verdict |
|---|---|---|
| Behaviorally validated injection across domains | MAS-FIRE (structural only), ErrPropBench (none) | **Partially open.** Semantic validation plus placebo is a real methodological improvement, but it is incremental and not a headline result |
| Counterfactual clean-vs-corrupted replay | ErrPropBench, CAR, AgenTracer, ReplayRCA | **Covered.** Use as a method, do not claim it as novel |
| Separating natural from injected errors | ErrPropBench (paired), AES (baseline offsets) | **Partly covered.** Fault signatures plus a noise floor are a refinement |
| Trace-level propagation measurement | ErrPropBench (node-level), Snowball (stage-level) | **Covered** |
| Recovery under hard token/call/latency limits | Self-Healing (single-agent, proxy cost) | **Open for MAS with measured resources** |
| Equal-budget recovery comparisons | Self-Healing (attempt-matched only) | **Open** across resource dimensions and against matched-compute resampling |
| Cross-model, cross-domain transfer | ErrPropBench (3 Qwen, QA only), AES (4 models, 1 task) | **Partly open** (math + code + QA with 2 model families) |

## P5 addendum (2026-12-02): LLM-as-a-Verifier

| Work | Task domain | Workflow | Failure types | Injection | Verification | Recovery | Resource constraint |
|---|---|---|---|---|---|---|---|
| LLM-as-a-Verifier [FT] (arXiv:2607.05391v2) | Terminal agents, SWE, robotics, medical agents | Single agent, best-of-N candidates | None (natural successes and failures) | **None** | Continuous score (score-token expectation), pairwise; **no rewriting** | **None**; selection among N only | Pairwise-comparison budget (PPT O(Nk)); adaptive compute only as future work |
| **MultiAgentFailBench** | Math, supplied-context QA (v2 fault matrix) | Planner → executor → verifier chain | Controlled F1/F2 + placebo, natural errors kept separate | Typed messages at L1/L2, reference-validated | Binary rewriting verifier (E0); E5 candidate arms add detection-only, continuous and selective revision | Direction C: budget-constrained recovery (P6+) | Calls and tokens per run, matched baselines |

The overlap is in verification **scoring**, which our candidate E5 would reuse. The paper does not cover fault injection, inter-agent propagation, rewriting-verifier degradation or recovery. Any novelty statement awaits the pre-P6 search.
