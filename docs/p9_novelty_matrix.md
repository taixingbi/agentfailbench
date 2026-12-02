# P9 related-work comparison and novelty matrix (P9-B02)

Date: 2026-12-02 (UTC).

**Builds on:** `docs/p6_literature_update.md` and `docs/p6_novelty_review.md` (P6), which are unchanged. This update adds direct re-reads of the two closest papers, venue checks, SCoRe, RL orchestration, format sensitivity, redundancy and budgeted recovery.

**How the papers were read:**
- All reading was done by retrieval agents.
- Tags: [FT] full text read verbatim; [PFT] partial; [ABS] abstract or listing only; *(S)* = model-extracted summary of unread text (re-check before citing).
- "Not found" means not found in what was read. It does not mean absent.

## 1. Metadata verification (P9)

| Work | Verified | Open |
|---|---|---|
| MultiAgentBench (Zhu et al.) | **ACL 2025 Long**, pp. 8580–8622, DOI 10.18653/v1/2025.acl-long.421 (ACL Anthology page) | — |
| MAST (Cemri et al., arXiv:2503.13657 v3) | 1,600+ traces; 7 frameworks; 14 modes; κ = .88 | **The NeurIPS 2025 D&B venue is not confirmed.** arXiv shows no venue. Cite as arXiv |
| SCoRe (Kumar et al., arXiv:2409.12917 v2) | Multi-turn online RL for self-correction. Reports Δi→c and Δc→i. Abstract: +15.6% MATH, +9.1% HumanEval | **The ICLR 2025 venue is not shown on arXiv.** The table numbers are *(S)*, with an internal text/table mismatch noted by the reader |
| "CoRL" (requested) | **Not identified.** No LLM self-correction or verifier-RL paper named CoRL was found; the name most likely refers to the Conference on Robot Learning | Nearest RL self-correction work: CoCoS (arXiv:2505.23060), S²R (arXiv:2502.12853), ScRPO (arXiv:2511.06065) [SR] |
| AVA (Patel) | TMLR 2026 per the GitHub README. `Budget(token_limit, tool_calls_limit, verify_calls_limit)`. GSM8K, MATH, HotpotQA, HumanEval. GPT-5 / GPT-4o | Full text unreadable (OpenReview challenge). Hard vs soft budgets unverified. No numbers read |
| LLM-as-a-Verifier (arXiv:2607.05391v2) | Unchanged from P5 [FT pp. 1–6, 11–16, 24–26] | — |

## 2. Re-read of the two closest papers

**arXiv:2610.15459, "When Messages Go Wrong"** (verbatim through §7):
- **Corruption source:** how "semantic corruption" and "valid-partial" content is generated (LLM or rule) is **not stated** in the text. The operator mappings are in the artifact, which was not read.
- **Falsity of corruption:** **not validated** against ground truth in the text read.
- **Controls:** clean runs use an "identity operation". **No meaning-preserving / placebo control.**
- **Verifier correct→wrong transitions:** not measured.
- **Recovery:** protection mechanisms (execution-side vs evidence protection) are compared. HTTP-request savings are reported, with **no token or budget accounting**.
- **Statistics:** 10,000 task-clustered bootstrap resamples, two-sided sign-flip permutation tests, Holm within dataset × metric family.

**arXiv:2609.36855, "When Upstream Messages Override Correct Answers"** (verbatim through §6; appendices *(S)*):
- **Design:** a 2 × 2 of message shown/hidden × evidence present/absent, on two-agent handoffs.
- **Corruption:** **LLM-rewritten** minimal edits that change the final answer line and one conclusion sentence.
- **Controls:** source-label relabeling, a matched two-branch control, delayed receipt, and a scoring control. These are **placebo-like controls on the framing of the message, not on its content**.
- **Recovery:** oracle error location helps; a wrong location does not. Message removal costs −20.7 to −25.4 pp on upstream-correct items. Breakeven detector precision is ≈ 66–94%.
- **Statistics:** McNemar, TOST, paired bootstrap (B = 10,000); Bonferroni *(S)*.

## 3. Related-work comparison matrix

| Work | Research question | Failure type | Failure location | Intervention | Placebo control | Verifier reliability | Recovery policy | Budget | Training | Main limitations | Overlap with MultiAgentFailBench | Remaining differentiation |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MAST [PFT] | Why do MAS fail? (taxonomy) | Natural, 14 modes | Whole trace | None (observational); prompt/topology interventions | No | FC3 verification failures, observational | No | No | No | Annotation-based; no causal estimates | Vocabulary for failure modes | We inject validated faults causally |
| MultiAgentBench [PFT] (ACL 2025) | Collaboration/competition quality | None | — | Topology / planning variants | No | No | No | No | No | No faults | Topology comparison precedent | Faults + verifier + recovery |
| When Messages Go Wrong (2610.15459) [FT §1–7] | Communication faults in MAS | Partial, semantic corruption, stale, timeout, non-delivery | Boundaries I2–I4 (incl. a Worker→Verifier handoff) | Interceptor at message boundaries; matched clean runs | **No** | Incorrect evidence acceptance reported; no C→I | Execution / evidence protection | HTTP requests only | No | Content truth not validated; corruption generator unstated | **High:** chain with verifier, paired clean runs, task-clustered bootstrap, sign-flip, Holm | Placebo arm; reference-validated typed corruption; verifier C→I on clean and faulted |
| Upstream Override (2609.36855) [FT §1–6] | Do upstream messages override correct answers? | LLM-rewritten conclusion reversal | Two-agent handoff | 2 × 2 shown/hidden × evidence | Framing controls (source label, two-branch); no content placebo | Receiver override (c→w) | Oracle-location removal / replacement | No | No | Two agents; LLM edits; oracle recovery | **High:** override effect on HotpotQA, paired design | Deterministic validated corruption; 3-role chain; location contrast; content placebo |
| ErrPropBench-10 (2611.31063) [FT, P0] | Model error propagation | LLM-injected fact/hallucination | Shared input or one node | Paired origin vs perturbed | No | No | One-node prompt restore / RAG | Token-cost ratios | No | Injection validity unchecked | Paired propagation measurement | Validity; placebo; verifier degradation |
| AgentChaos (ASE '26) [PFT] | Chaos engineering for agents | Transport/content faults (6) | HTTP layer | Deterministic patching | No | No | Framework-native | Call counts | No | ~4.6 triggered tasks/config; no tests *(S)* | Deterministic injection | Semantic, reference-validated faults |
| Minimal Repair Families (2608.29228) [FT] | Localize jointly necessary repairs | Deterministic numeric corruption | Fork-join messages | Clean-message restoration replay | No | No | Oracle repair families | Replay calls | No | Arithmetic pilot, 24 cases | Replay-and-restore mechanics | Propagation outcome study, placebo |
| SSCBench (2610.11514) [PFT] | Evidential validity of fault tests | Tool-observation mutations | Tool output | Fault contracts, revealability witness | Clean negative controls | No | No | No | No | Single agent | Validity concerns | MAS messages; placebo |
| SCG/SLIC (2607.18255) [PFT] | Contribution attribution | LLM hallucination (3 severities) | Per agent | LOO / C3 / Shapley | No (names the redundancy confound) | No | No | API-call savings | No | Rubric outcomes | Redundancy confound | We measure it (F1 × context) |
| DISC (2606.21724) [PFT] | Reliable self-correction | Natural errors | Single model | Gated verify–judge–correct | No | **Degradation counts** | Gate | API calls | No | Single agent | Harmful correction | MAS, injected faults, placebo |
| SeVRA (2606.19808) [PFT] | Think again or think longer? | Natural | Single agent | Learned gates | No | Harmful flips | Selective verify | **Hard token caps, measured tokens; tuned-budget baseline** | Gate fine-tuning | Single solver family | **High** for recovery framing | MAS state, inter-agent faults |
| AVA (TMLR 2026) [README] | Anytime verified agents | Natural | Single agent | Budgeted search / verify cascades | No | Unknown | Adaptive allocation | Token/tool/verify budgets | No | Text unread | Same datasets; budgeted verification | MAS; harmful-recovery accounting |
| SCoRe (2409.12917) [PFT] | RL for self-correction | Natural | Single model, 2 turns | Multi-turn RL with shaped reward | No | **Δc→i reported** | Learned self-correction | No | **RL fine-tuning** | Single model | Harmful-correction metric | No training; MAS; placebo |
| LLM-as-a-Verifier (2607.05391) [FT part] | Continuous verification | Natural | Trajectories | Score-token expectation, pairwise | No | Selection accuracy | Best-of-N | Pairwise budget | No | Needs logits | **Continuous scoring (we reuse the idea)** | No claim on scoring |
| Puppeteer orchestration (2505.19591, NeurIPS 2025) [ABS] | RL orchestrator for MAS | — | Orchestration | RL-trained orchestrator | No | No | Agent sequencing | Compute reduction | **RL** | — | RL orchestration | Recovery under faults; harmful-recovery penalty |
| Router-R1 (2506.09033) / ToolOrchestra (2511.21689) / SkillOrchestra (2602.19672) [ABS] | Cost-aware routing | — | Model/tool choice | RL routers; skill-based critique | No | No | Routing | Cost in reward | RL / skill models | Routing collapse *(SkillOrchestra)* | Cost-aware decisions | Recovery decisions after verification |
| CB-Orchestrator (2610.13064), Pathwise-Budgeted Routing (2611.05835), SCBT (2610.25455) [ABS] | Bandit workflow/route/repair choice | — | — | Contextual bandits | No | No | Retry / patch reuse | Budgeted | Bandits | Abstract-only | Bandit precedent for our RL follow-up | Faults + verifier unreliability |
| Sclar et al. (ICLR 2024, 2310.11324) [ABS] | Prompt-format sensitivity | Formatting | Prompt | Format variations | Formatting is the treatment | No | No | No | No | Few-shot single prompts | Format sensitivity is known | Formatting as a **placebo reference** for inter-agent faults |
| SafeRoute-MAS (2611.13454) [ABS] | Redundant specialist messages | — | Message routing | Drop/keep messages | No | No | No | Token reduction | No | No selector advantage established | Redundancy | F1 × context mechanism |

## 4. Verified findings vs candidate novelty

**Established, so not claimed:**
- paired fault vs clean execution;
- message-boundary injection in verifier chains;
- task-clustered bootstrap, sign-flip tests and Holm;
- upstream overrides of correct answers;
- harmful self-correction and its gating;
- continuous verifier scores;
- budget-aware selective verification for single agents;
- RL / bandit orchestration and routing;
- prompt-format sensitivity;
- redundancy confounds in attribution.

**Candidate contributions** (not found in what was read; final status in `docs/paper_contributions.md`, set after the P7/P8 evidence):
1. A **content-level, meaning-preserving placebo** as the reference arm for inter-agent fault effects. The closest analogues are framing controls (2609.36855) and identity operations (2610.15459).
2. **Reference-validated, deterministic, type-matched** factual corruption of typed message fields, with invalid-candidate accounting.
3. A **within-chain location contrast** (planner→executor vs executor→verifier) under a common placebo reference, with verifier C→I measured on clean, placebo and faulted branches.
4. A **context-redundancy mechanism test** (F1 × executor context) with restriction cost reported separately.
5. **Budget-constrained selective recovery in a multi-role chain**, with logged outcomes for every action (an exact single-step off-policy evaluation), harmful-recovery accounting and matched-compute baselines. Single-agent precedents: SeVRA, AVA. Bandit precedents: CB-Orchestrator, SCBT.

**No "first" claims.** Every item above is framed as "we did not find prior work that …", and the search limits are stated.
