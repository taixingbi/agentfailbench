# Literature Review — P0

Date: 2026-11-27. Reviewer: Claude Code (P0 execution).

## Verification levels

Every claim below carries one of these tags. Treat lower levels as provisional.

| Tag | Meaning |
|---|---|
| **[FT]** | Read from the full text in this session |
| **[PFT]** | Full text partly read (sections noted); the rest came from a model-extracted summary |
| **[ABS]** | Read from the arXiv/ACL abstract page only |
| **[SR]** | Search-result snippet only; not opened. Do not cite numbers from these without re-checking |
| **[REPO]** | Checked against the GitHub API or repository files |

No URL in this document was invented. Every repository URL was checked with the GitHub API (`gh api repos/...`) or appears verbatim in the paper's text.

---

## 1. Mandatory references

### 1.1 MAST — Why Do Multi-Agent LLM Systems Fail? (Cemri, Pan, Yang, et al.)

- arXiv:2503.13657 (v1 Mar 2025, v3 Oct 2025). NeurIPS 2025 Datasets & Benchmarks. [SR]
- Repository: https://github.com/multi-agent-systems-failure-taxonomy/MAST [REPO]. It is active, has no LICENSE file, and contains `traces/`, `taxonomy_definitions_examples/`, `inter_annotator_agreement_annotations/` and `llm_judge_pipeline.ipynb`.
- Dataset: HF `mcemri/MAST-Data`, license CC-BY-4.0 [REPO via HF API].
- Taxonomy: 14 failure modes in 3 categories. The mode names were verified from `definitions.txt` [REPO]:
  - **FC1 Specification / system design:** 1.1 Disobey Task Specification, 1.2 Disobey Role Specification, 1.3 Step Repetition, 1.4 Loss of Conversation History, 1.5 Unaware of Termination Conditions.
  - **FC2 Inter-agent misalignment:** 2.1 Conversation Reset, 2.2 Fail to Ask for Clarification, 2.3 Task Derailment, 2.4 Information Withholding, 2.5 Ignored Other Agent's Input, 2.6 Action-Reasoning Mismatch.
  - **FC3 Task verification / termination:** 3.1 Premature Termination, 3.2 Weak Verification, 3.3 No or Incorrect Verification.
- Scale: v3 reports >1,600 annotated traces over 7 frameworks. Expert IAA κ = 0.88, and the LLM judge reaches κ ≈ 0.77 vs experts (v2). [SR]
- **Relevance:** MAST is observational. It catalogues naturally occurring failures and does not inject or control them. It gives us the external vocabulary to map our operators onto (see `failure_taxonomy.md`). MAST traces must stay separate from controlled samples (plan §7.1).
- **Not verified:** full text of MAST was not read this session. Re-read §3–4 before writing Related Work.

### 1.2 MultiAgentBench / MARBLE (Zhu, …, Ji, You)

- ACL 2025 Long, pp. 8580–8622, DOI 10.18653/v1/2025.acl-long.421; arXiv:2503.01935. [SR/ABS]
- Repository: https://github.com/ulab-uiuc/MARBLE [REPO]. MIT license, active (last push 2026-11-16).
- Content [ABS]: milestone-based KPIs for collaboration and competition. Compares star, chain, tree and graph coordination topologies plus strategies such as group discussion and cognitive planning. It reports that graph is best in the research scenario and that cognitive planning adds about 3% milestone achievement. Domains range from collaborative coding to games.
- **Relevance:** a topology-comparison precedent (E4) and a later validation source. It has **no fault injection** and no recovery or budget study [ABS; to be confirmed in full text].

### 1.3 Agent Error Simulator (AES) (Bateman, Cernuda Garcia, Logan, Nicolae, Cappello, Sun, Kougkas)

- IEEE eScience 2026, pp. 383–391, DOI 10.1109/eScience70237.2026.00052. The PDF title is "Agent Error Simulator: Fault Injection for Testing Recovery in Agentic Workflows", while the IIT citation file omits "Recovery". [FT]
- Repository: https://github.com/Keith-Bateman/agent-error-simulator [REPO]. Public, **no detected license**, last push 2026-06-09.
- **Task:** a single synthetic task, a Riemann-sum integral of 2 − x + 0.5x² over [0, 3] = 6.0. Metric: absolute error |R − 6.0|. [FT]
- **Workflow:** hierarchical planner → N parallel workers (2–8) → aggregator, with a `compute_riemann` tool. [FT]
- **Injection:** a transparent Flask proxy rewrites model HTTP responses after the real call executes. [FT] Fault types:
  - **format:** prose replaces JSON.
  - **logic:** the numeric field is scaled, ×−1 by default.
  - **tool_call:** an HTTP error from the tool.
  - Faults are addressed by role, index and step. Detection timing is configurable (immediate, lag-k, aggregator-only, silent).
- **Scale:** 194 jobs in 10 groups, 4 models (Qwen2.5-Coder 32B, Gemma4 27B, Mistral 7B, Granite4 2B) on Ollama/GH200. [FT]
- **Findings** [FT]:
  - Format and tool faults are recovered universally.
  - Logic-fault recovery depends on model size, with a threshold between 7B and 27B.
  - An aggregator logic fault is catastrophic for every model.
  - Planner faults are harmless, but only because the coordinator falls back to equal-width partitioning, so they are absorbed by the framework.
  - Detection timing has **no** effect.
- **Statistics:** no repetitions, CIs or significance tests. Future work explicitly lists "repeated trial variance estimation". [FT]
- **Recovery:** the authors write "rather than implementing recovery, it characterizes the baseline model behavior". There are no recovery policies and no budgets. [FT]
- **Relevance:** the closest prior work in *spirit* (controlled, declarative, deterministic injection in a planner/worker workflow, studying role and location effects). It differs on scope: one task, one domain, n = 1 per cell, no semantic validation of injections, no placebo or noise floor, no recovery policy, no budget.

### 1.4 ErrPropBench-10 / REPA (Yu, Lu, Wang, Hu, Sun)

- arXiv:2611.31063v1, cs.MA, 23 Nov 2026, "From Local Errors to System Failures: Modeling and Benchmarking Error Propagation in Multi-Agent LLM Systems". Affiliations: SMU, Nankai, Tianjin U. [FT, HTML read in full]
- **No code or data URL appears in the paper.** [FT]
- **Benchmark** [FT]:
  - 10 settings: 7 knowledge domains (LLM-authored questions from public texts; only 7 domain names are listed explicitly) plus HotpotQA (distractor validation), 2WikiMultiHopQA (dev) and MuSiQue-Ans v1.0 (dev).
  - 100 dev / 20 validation / 30 test per setting, with disjoint fact sets.
- **Workflows:** sequential, parallel voting, debate, hierarchical, finite-round feedback and mesh, plus 3 single-agent baselines. The single-agent baselines are explicitly *not* token-matched. [FT]
- **Injection** [FT]:
  - Families: Fact, Hallucination, plus auxiliary ScFaith and TaskIrr.
  - An LLM injector makes "a minimal fluent edit".
  - Exposure is either common (all agents receiving the shared input) or localized (a single node).
  - **No separate injection-validity check.** The observer was "not fully label-blind".
- **Design** [FT]:
  - Paired Origin vs perturbed execution of the same instance under the same configuration.
  - Per-node input/output discrepancy is scored by an LLM observer (DeepSeek-V4-Pro, CCC 0.87 Fact / 0.60 Hallu vs reference judges).
- **Model:** REPA fits linear propagation maps per agent with non-negative ridge regression and predicts endpoint discrepancy. Mean Spearman is 0.84 for REPA vs 0.47 for direct regression. [FT]
- **Recovery** [FT]:
  - (a) Restore the role prompt at **at most one node**, chosen by REPA vs random, endpoint or local-difference. Midpoint 0.17 → 0.31 vs healthy 0.32.
  - (b) Fault localization: 0.77 vs 0.43.
  - (c) REPA-guided single-node RAG at 0.55–0.60 of Global's token cost.
- **Statistics:** bootstrap 95% CIs (2,000 draws, seed 42), Spearman, MAE, Lin's CCC. [FT]
- **Models:** Qwen2.5-14B-Instruct, Qwen3.5-9B, Qwen3.5-122B-A10B. [FT]
- **Relevance:** **heavily overlaps candidate direction B** (paired clean/perturbed execution with node-level propagation measurement). It also touches C, through a one-node repair budget and token-cost comparisons. It does not report: semantically validated deterministic operators, a clean-vs-clean replay noise floor, multi-dimensional hard budgets (calls, tokens, latency), equal-budget policy sweeps, correct→wrong damage accounting on clean tasks, code or math domains, or single-agent matched-compute baselines.

---

## 2. Additional related work found

### 2.1 Controlled fault injection in multi-agent systems

- **MAS-FIRE** (Jia, Deng, Chen, Wang, Zheng; Sun Yat-sen U.), arXiv:2602.19843, Feb 2026. [PFT §1–7.1]
  - **Taxonomy:** 15 fault types. Intra-agent: planning, memory, reasoning, action. Inter-agent: configuration, instruction, communication.
  - **Injection mechanisms:** prompt modification, response rewriting (an LLM injector for semantic faults, rules for structural faults), and message-routing manipulation.
  - **Systems and tasks:** MetaGPT/HumanEval (164 tasks), Table-Critic/WikiTQ (400), Camel/WebShop (251). Models GPT-5 and DeepSeek-V3.
  - **Metrics:** robustness score RS_f is defined on clean-successful tasks, plus an occurrence / local-recovery / end-to-end triplet.
  - **Behavioral analysis:** a four-tier fault-tolerance behavior taxonomy, annotated by a GPT-5 judge (κ = 0.94 vs humans).
  - **Validity and statistics:** "99% success rate" counts structural integrity checks only, with **no semantic validation**. The paper states "All evaluations are single-trial (Pass@1)". There is no noise floor, no replay, and **no budget or cost accounting**.
  - Data: https://github.com/wxhhxn/MASFIRE [REPO; no license].
  - **Overlap:** substantial with direction A (multi-domain controlled injection, including HumanEval).
- **On the Resilience of LLM-Based Multi-Agent Collaboration with Faulty Agents** (Huang, Zhou, Jin, et al.), arXiv:2408.00989, v4 May 2025, ICML 2025 poster. [ABS]
  - AutoTransform and AutoInject introduce faulty agents and message errors across 4 tasks, 6 systems and 3 structures. The hierarchical structure is most resilient.
  - Challenger and Inspector recovery recovers up to 96.4% of errors. There is no budget framing.
  - Code: https://github.com/CUHK-ARISE/MAS-Resilience [REPO; GPL-3.0].
- **The Hallucination Snowball** (Singh, Pawar), arXiv:2608.14588, ICML 2026 FAGEN workshop. [ABS]
  - 346 injected hallucinations at stage 1 of a 4-agent FinanceBench pipeline, modeled as a Markov chain over stages.
  - Detection falls from 72.0% to 50.9% by stage 4.
  - Boundary verification gates cut survival from 58.4% to 16.2%. It prescribes where to allocate verification, but not under a measured budget.
- **Hallucination Cascade** (Jamshidi, Moradi Dakhel, Nafi, Khomh), arXiv:2606.07937. [SR]
  - Reports net *attenuation* of hallucination across 3-agent chains.
  - This contrasts with Snowball's amplification and supports the plan's rule not to assume degradation.

### 2.2 Failure attribution and counterfactual replay

- **Who&When** (Zhang et al.), arXiv:2505.00212, ICML 2025. [SR]
  - 127 MAS failure logs with agent and step annotations. Best agent-level accuracy is 53.5% and step-level 14.2%.
  - Code: https://github.com/mingyin1/Agents_Failure_Attribution [REPO; MIT].
- **AgenTracer** (Zhang, Wang, Chen, et al.), arXiv:2509.03312, ICLR 2026. [ABS]
  - Builds the TracerTraj dataset via counterfactual replay plus programmed fault injection, then trains an 8B attributor.
- **Causal Agent Replay** (Shah), arXiv:2606.08275. [ABS]
  - Runs a structural-causal do-intervention on a step, re-executes forward, and measures the outcome shift, with a Shapley estimator.
  - Validated on synthetic SCMs only.
- **EDGE** (Hou, Pitre, Fang, +1), arXiv:2609.01360, EMNLP 2026. [ABS]
  - Builds an error dependency graph, keeps the edges that counterfactual rollouts confirm, and evaluates on MAST and TRAIL.
- **ReplayRCA** (Canale, Soulis), arXiv:2610.41025. [ABS]
  - Scores a diagnosis by substituting an action and continuing. "Causal repair" is continuation success minus a **paired placebo**.
  - Single-agent setting (OpsWorld).
- **Attributing Agent Failures … Needs an Executed Counterfactual** (Pakhomov, Nijkamp), arXiv:2611.05650, NeurIPS 2026 IAB workshop (non-archival). [ABS]
  - Hash-identical restored snapshots diverged from the live continuation in 9 and 20 of 24 states, until the RNG stream position was restored.
  - **This directly affects our replay design:** pairing is not deterministic merely because the inputs are identical.

**Implication:** counterfactual replay as a measurement device is now well established (CAR, AgenTracer, ReplayRCA, EDGE, ErrPropBench). Direction B is **not novel as a headline contribution**.

### 2.3 Recovery and budget-aware agents

- **Self-Healing Agentic Orchestrators** (Suresh Babu, Agrawal), arXiv:2606.01416, preprint. [PFT ~35%]
  - Single orchestrator. 100 synthetic tool tasks with 7 tool/runtime fault classes.
  - Compares static, retry-only, ReAct-style, full replanning and self-healing.
  - The recovery budget tuple is attempts, latency, cost and depth. A matched recovery-budget sweep over {1, 2, 3, 5} attempts is reported. Cost is a **call-count proxy**, latency is **simulated**, and no CIs are reported (per summary).
  - Code: https://github.com/R-Suresh/self-healing-agentic-orchestrator [REPO; MIT].
  - **Closest prior work to direction C.** It differs in being single-agent, using synthetic tool faults rather than semantic inter-agent message faults, using proxy rather than measured cost, and having no damage-on-clean-tasks accounting.
- **Same Error, Different Recovery** (Woo, Conde, Reviriego), arXiv:2611.11581. [ABS]
  - How the delivery of tool errors (placement, history, turn structure) changes recovery across 13 open models.
  - Delivery format is a confound for our F4 tool-failure operator.
- **BAGEN: Are LLM Agents Budget-Aware?** arXiv:2606.00198. [SR]
  - Early stopping saves 28–64% of tokens on failing trajectories at a cost of −1.6 to −4.2 pp success.
- **MeterRouter** arXiv:2611.34327. [SR] Budget-aware role/LLM routing for MAS under a monetary budget. This is routing, not recovery.
- **Token Budgets: 63 budget-overrun incidents** arXiv:2606.04056. [SR] Budget enforcement in practice.

### 2.4 Single- vs multi-agent at matched compute (motivates baseline B1)

- Several works report that multi-agent debate rarely beats self-consistency or CoT at equal compute, and can get worse with more compute (e.g., arXiv:2502.08788, 2406.06461, an ACL 2026 SRW paper). [SR only; verify before citing]
- **Large Language Models Cannot Self-Correct Reasoning Yet** (Huang et al.), arXiv:2310.01798, ICLR 2024. Intrinsic self-correction without external feedback often fails to help or hurts. [SR]
- **Implication:** any recovery gain must be compared against spending the same budget on plain resampling or voting.

---

## 3. Synthesis of what is covered and what is open

| Capability | Covered by | Status |
|---|---|---|
| Natural failure taxonomy | MAST, Who&When | Covered |
| Controlled injection, multiple domains | MAS-FIRE, Huang et al., ErrPropBench | **Covered** |
| Deterministic programmatic injection | AES (single task), MAS-FIRE (structural faults) | Partly covered |
| Semantic validation of each injection | none found | **Open, but narrow** |
| Placebo or non-semantic controls | ReplayRCA (action placebo, single-agent) | Mostly open for MAS messages |
| Paired clean/perturbed execution | ErrPropBench, CAR, AgenTracer, ReplayRCA | **Covered** |
| Clean-vs-clean replay noise floor | not found in MAS injection papers; replay-fidelity problem shown by 2611.05650 | Open, methodological |
| Node-level propagation measurement | ErrPropBench (LLM observer), Snowball (stage-level) | **Covered** |
| Recovery policy comparison | Huang (Inspector), Self-Healing (single-agent), ErrPropBench (one-node repair) | Partly covered |
| Equal-budget recovery sweeps | Self-Healing (attempts only, proxy cost, single-agent) | **Partly open** |
| Multi-dimensional hard budgets (calls, tokens, latency) measured on a real server | none found | **Open** |
| Recovery damage on clean tasks (correct→wrong) | not reported in the above | **Open** |
| Matched-compute single-agent baseline in fault/recovery studies | ErrPropBench says it is *not* token-matched | **Open** |
| Cross-domain (math + code + QA) recovery under a budget | none found | **Open** |

## 4. Caveats on this review

- The field is moving very fast. ErrPropBench-10 appeared 4 days before this review. A re-search is required before submission and at P6 freeze.
- Most 2026 sources are unreviewed preprints. Reported numbers may change across versions, as they did for Huang et al. between v3 and the ICML poster.
- Not read in full this session: MAST, MultiAgentBench, Who&When, Huang et al., CAR, EDGE, AgenTracer, Snowball, BAGEN, and the second half of Self-Healing and MAS-FIRE.
- "No prior work found" is not the same as "no prior work exists". Searches were English-language web/arXiv only.

## 5. To evaluate before P6

| Reference | Status | Why it may matter | Action |
|---|---|---|---|
| "LLM-as-a-Verifier", arXiv:2607.05391v2 | **Read 2026-12-02 (P5-B06): [FT]** for PDF pp. 1–6, 11–16 and 24–26 (§1–3, §5.2–9, App. A, B.1); [PFT] for §4 in-text numbers (Fig. 4 read directly). See `docs/p5_verifier_extension_design.md` §1 | Training-free continuous verifier (an expectation over score-token probabilities) with budgeted pairwise best-of-N selection (PPT). Scaling over granularity, repetitions and criteria. Progress proxy; dense single-turn RL reward. **No** answer rewriting, multi-agent propagation, fault injection or recovery | Basis for the candidate E5 (detection-only / continuous / selective-revision arms). "Adaptive compute allocation guided by the verifier's own uncertainty" is listed as **future work** (App. A). That does **not** by itself establish our novelty; a broader search is due before P6 (D-033, D-042). |

## 6. P5 literature update (2026-12-02)

**LLM-as-a-Verifier (Kwok et al., arXiv:2607.05391v2) [FT; §4 details PFT]**
- **Contribution:** continuous verification scores computed as the expectation of score-token probabilities (Eq. 3.1). Pairwise Bradley–Terry preferences (Eq. 3.2). A budgeted Probabilistic Pivot Tournament for best-of-N selection, O(N²) → O(Nk). Verification scaling over granularity G, repetitions K and criteria C.
- **Results:** state-of-the-art selection on Terminal-Bench V2 (86.5%), SWE-Bench Verified (78.2%), RoboRewardBench (87.4%) and MedAgentBench (73.3%). Progress proxy (VOC). Dense rewards improve DSRL-SAC (≈1.8×) and GRPO (≈1.1×) sample efficiency.
- **Stated limitations (App. A):** requires logits; the scaling axes are not exhaustive; adaptive, uncertainty-guided compute is future work; RL is single-turn only.
- **Overlap with this project:**
  - (i) It is a **selector and scorer**, not a rewriting verifier. Our E0/P4 degradation channel (answer-emitting `revise`) is absent there by design.
  - (ii) It does not study multi-agent pipelines, injected faults or propagation.
  - (iii) Budget appears as selection cost and future-work adaptive allocation, not as recovery under a call budget.
- **Implication:** it supplies a scoring primitive for E5 (candidate, `docs/p5_verifier_extension_design.md`). It does not cover our fault-injection and recovery questions.
- **Novelty caution:** adjacent work on adaptive or selective verification may exist outside this paper. The broader search listed in §5 is still required before P6.
