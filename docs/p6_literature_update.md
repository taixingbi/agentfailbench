# P6 literature update (P6-B02)

Date: 2026-12-02 (UTC). Search window: arXiv and venue pages up to 2026-12-01. It extends `docs/literature_review.md` (P0, §1–§4; P5, §5–§6), which is unchanged.

## 0. How this was read

- **Search:** 10 web searches covering the ten topics in the P6 authorization §6.
- **Reading:** six retrieval agents read 19 papers through arXiv HTML, abstract pages or venue listings. I did **not** open any page myself in this block. Every reading below therefore comes through an agent report.
- **Truncation:** most HTML fetches were truncated at about 30–40% of the page. Agents marked anything outside the verbatim range as coming from a model-extracted summary.
- **Tags** (same scheme as `literature_review.md`):
  - **[FT]:** the agent read the full text verbatim.
  - **[PFT]:** part of the text was read verbatim. Numbers outside that range are marked *(summary)* and must be re-checked before citing.
  - **[ABS]:** abstract or listing page only.
  - **[SR]:** search snippet only.
- **Repositories:** code URLs are as stated on the paper pages. None were opened.
- **Limits:**
  - "Not found" means not found in these searches; it does not mean absent from the literature.
  - Nearly all 2026 items are unreviewed preprints. AgentChaos (ASE '26) and AVA (TMLR 2026) are the stated exceptions.

## 1. Mandatory references: metadata re-verification

| Work | Verified now | Discrepancy with P0 record |
|---|---|---|
| **MAST**, arXiv:2503.13657 (Cemri, Pan, Yang, Agrawal, Chopra, Tiwari, Keutzer, Parameswaran, Klein, Ramchandran, Zaharia, Gonzalez, Stoica) [PFT] | v3, 26 Oct 2025 (v1 17 Mar, v2 22 Apr 2025)<br>1,642 annotated traces, 7 frameworks (MetaGPT, ChatDev, HyperAgent, AppWorld, AG2, Magentic-One, OpenManus)<br>14 modes in 3 categories<br>Human κ = 0.88; o1 few-shot judge κ = 0.77 (accuracy .94); zero-shot κ = .58<br>Interventions (prompt, topology) on AG2/GSM-Plus and ChatDev *(summary)*: GPT-4 MathChat 84.75 → 89.75 (prompt), 85.50 (topology, Wilcoxon p = .4); ChatDev 25.0 → 34.4 / 40.6<br>**No fault injection** | The arXiv page and the HTML state **no venue**. The P0 note "NeurIPS 2025 D&B" was [SR] and is not confirmed on arXiv: cite as arXiv until the venue is checked on the proceedings site. FC3 mode names are FM-3.2 "No or incomplete verification" and FM-3.3 "Incorrect verification" *(summary)*. The P0 wording ("Weak Verification", "No or Incorrect Verification") came from repository `definitions.txt` and may differ by version |
| **MultiAgentBench**, arXiv:2503.01935 (Zhu, Du, Hong, Yang, Guo, Wang, Wang, Qian, Tang, Ji, You) [PFT] | Latest v2, 18 Nov 2026. 6 scenarios (research, Minecraft, database, coding, werewolf, bargaining); star / chain / tree / graph; task score and coordination score. **No fault injection, propagation, recovery or budget study** in the read sections (appendix from A.6 onward not read) | arXiv shows no venue. The ACL 2025 DOI (10.18653/v1/2025.acl-long.421) in P0 was [SR/ABS] and is unchanged here. Verify on the ACL Anthology before citing |
| **LLM-as-a-Verifier**, arXiv:2607.05391v2 | Unchanged from P5 (D-042) [FT for pp. 1–6, 11–16, 24–26] | — |
| ErrPropBench-10, AES, MAS-FIRE, Huang et al., Who&When, AgenTracer, CAR, EDGE, ReplayRCA, Pakhomov & Nijkamp | Not re-read in P6. The P0 records stand | — |

## 2. New work found in P6

### 2.1 Message-level fault injection in multi-agent pipelines (closest to the confirmatory study)

**"When Messages Go Wrong: Understanding Communication Faults in LLM-Based Multi-Agent Systems"**
- Zhou, Zhang, Yu, Chen, Wu. arXiv:2610.15459v1, 11 Oct 2026, cs.SE. Code: github.com/SonGoKu21/mas_communication. [PFT, most sections verbatim]
- **Design:**
  - AutoGen topologies: Sequential (Planner → Worker → Verifier → Decision), Flat and Hierarchical.
  - 100 tasks (WebArena Shopping/Admin/Reddit, SWE-bench, TheAgentCompany); 3 models; 3 repetitions.
  - An interceptor transforms messages at boundaries I2–I4. Faults: valid-partial, **semantic corruption**, stale replay, deadline timeout, non-delivery.
  - 18,900 scheduled executions; 15,882 faults applied, with applied-ness verified against the trace.
- **Statistics:**
  - Matched clean runs (identity) paired on task, configuration, position and repetition.
  - 10,000 task-clustered bootstrap resamples; two-sided **sign-flip permutation tests**; **Holm** within dataset × metric family.
- **Findings:**
  - 89.4% of applied faults have a recorded MAS consequence and 80.2% end in failure; 20.7% are silent failures.
  - Flat topology success 53.0% vs Sequential 3.3%.
- **Not reported (in the text read):**
  - a semantic-preserving placebo or noise floor;
  - a ground-truth check that the corrupted content is false;
  - deterministic, reproducible corruption rules (not stated);
  - verifier-induced correct→wrong degradation;
  - cost or budget accounting.
- **Implication:** paired fault-vs-clean execution in a planner→worker→verifier chain, with task-clustered bootstrap, sign-flip tests and Holm, is **established methodology** for 2026. We adopt the same statistical machinery and claim none of it.

**"When Upstream Messages Override Correct Answers: A Controlled Study of Multi-Agent LLM Collaboration"**
- Gong, Zhang, Gao, Shen, Fan, Wang, Wang, Liu, Wang, He (USTC, Alibaba Qwen, NUS). arXiv:2609.36855v1, 29 Sep 2026. [PFT]
- **Design:**
  - Two-agent draft→review handoff on BIRD, **HotpotQA**, LBM, 2Wiki and DROP.
  - 2 × 2: evidence present/absent × message shown/hidden.
  - **LLM-rewritten** conclusion reversals; minimal edits change the final answer line and one sentence, with token-F1 ≥ .90 to the original.
  - Correctness is labelled against ground truth.
- **Statistics:**
  - Paired per-item design: McNemar, exact tests, paired bootstrap CIs, TOST (±5 pp).
  - Bonferroni in one table *(summary)*.
  - A matched-review control adds a second review call in the hidden branch.
- **Findings:**
  - Up to 32% of correct answers are overridden.
  - HotpotQA minimal edit: 9/81 (gpt-4o-mini), 10/80 (deepseek).
  - 77/82 audited c→w transitions adopt the peer's answer *(summary)*.
- **Not reported:**
  - a semantic-preserving placebo;
  - deterministic operators;
  - more than two agents or location contrasts;
  - budget.
- **Implication:** "corrupted upstream messages flip correct downstream answers", measured by paired correctness transitions on HotpotQA, is **established**. Our H1/H2 effect direction is expected, not a discovery.

**"Localizing Emergent Failures in Agentic AI: Recovering Minimal Repair Families via Counterfactual Replay"**
- Li, Song, Yao, Li. arXiv:2608.29228v2, 6 Sep 2026. [FT]
- **Design:**
  - Four-agent fork-join A → {B, C} → D.
  - **Deterministic numeric corruption** of inter-agent messages; repair by restoring the paired clean message and re-running downstream.
  - 120 symbolic DAGs plus a 24-case arithmetic pilot with Qwen2.5-1.5B (temperature 0).
- **Findings:** exact family recovery 1.000; replay-call savings of 55%.
- **Not reported:**
  - propagation as an outcome;
  - placebo, identity or noise floor (only a distractor event and out-of-scope controls);
  - a natural-language task population.
- **Implication:** deterministic message corruption with clean-message restoration is used as an **attribution device**. Our replay-and-restore mechanics are not novel.

**"AgentChaos: Chaos Engineering for Agent Systems via Programmatic Fault Injection"**
- Tan, Sun, Shi, … , Lo. arXiv:2608.06790v1, 7 Aug 2026; ASE '26, DOI 10.1145/3832783.3837437 (page header). [PFT]
- **Design:**
  - Deterministic HTTP-layer injection (httpx patching) into the `content` / `tool_calls` fields.
  - 6 fault types (Error, Timeout, Empty, Truncate, Corrupt, Schema).
  - AutoGen, MAD, MapCoder, EvoMAC and Mini-SE on **HumanEval**, MBPP, MMLU-Pro, MATH-500 and SWE-bench Pro *(summary)*; 3 seeds *(summary)*.
- **Findings:**
  - Δpass@1 ranges from 0.87% to 49.66%.
  - About 4.6 triggered tasks per configuration; **no significance tests** *(summary)*.
- **Not reported:** semantic validity, placebo.
- **Implication:** programmatic, deterministic injection across MAS frameworks is **peer-reviewed prior art**. Its faults are structural and transport-level rather than ground-truth-validated factual corruption.

**"Measuring What Tool-Using LLM Agents Actually Do: Structured Validation, Causal Error Propagation, and Fabricated Tool Use"**
- Gurram. arXiv:2604.16706v3, 7 Nov 2026. [PFT]
- **Design:**
  - Single agent.
  - **Deterministic** substitution of one schema-valid wrong tool argument, paired with a clean run: 1,085 pairs, 7 models, temperature 0.
  - Exact McNemar, **task-cluster bootstrap**, Wilson CIs, and a negative-control stratum.
- **Finding:** error rate +22.0 pp [18.4, 25.5]. An LLM-judge ensemble attenuates the measured effect to +2.5 pp.
- **Implication:** deterministic single-unit corruption with paired clean runs and a deterministic validator exists for single agents. The validator-vs-judge attenuation result supports our reference-based, LLM-free validation.

### 2.2 Validity of fault-injection evidence, replay fidelity, redundancy

**SSCBench**
- He, Dong, Guo, Liu, Xu. arXiv:2610.11514v1, 8 Oct 2026, cs.SE. [PFT]
- **Design:**
  - Single-agent τ-bench (retail, airline). Four observation-mutation operators; 1,191 faulted executions.
  - Fault "contracts" specify counterevidence; admission requires a pre-use revealability witness.
  - Clean-solved gating and 40 clean oracle negative controls *(summary)*.
- **Argument:** the same admitted fault can yield different evidential conditions across executions, so per-execution evidence should be reported before "adoption" is read as failure.
- **Implication:** this supports reporting per-branch evidence (taxonomy v2) and **not** reading every wrong answer as propagation. It does not use a semantic-preserving placebo.

**Replay Fidelity in LLM Agent Evaluation (AppWorld)**
- Liu, Lu. arXiv:2611.11216v1, 8 Nov 2026. [ABS]; the HTML returned 404 and the PDF did not decode.
- **Findings:**
  - 71 failed executions, 284 fixed-code replays.
  - With an RNG reset, 68/71 replays are admitted, against 42/71 with only declared settings.
  - Four hidden-state discrepancies occur despite matching outputs.
- **Implication:** together with Pakhomov & Nijkamp (P0), this confirms that replay fidelity must be measured. Our identity branches do this (36/36 success agreement in P5).

**Semantic Cooperative Games (SCG/SLIC)**
- Jiang, Zhu, Zhu. arXiv:2607.18255v2, 1 Oct 2026. [PFT]
- **Design:** contribution attribution in 3- and 4-agent workflows, with injected hallucinations at weak, medium and strong severity.
- **Findings:**
  - Leave-one-out and C3 reruns are "unreliable" under **redundancy**, when downstream agents can reconstruct the removed content.
  - Injected corruption can reflect "both semantic disruption and structural sensitivity" *(summary)*.
- **Implication:** this is independent support for two of our design decisions:
  - F1 under full context is confounded by redundancy (P5: re-derivation in 33/48).
  - A **semantic-preserving placebo** is needed to separate semantic from structural sensitivity. SCG states the confound but does not use such a placebo for its experiments.

### 2.3 Verifier-induced degradation and harmful self-correction

| Work | Setting | Correct→wrong evidence | Relevance |
|---|---|---|---|
| **DISC**, arXiv:2606.21724v1, Yin, Ken, Stremmel (Thomson Reuters Labs) [PFT] | Single/cross-model verify–judge–correct loop, K ≤ 3; BIG-Bench Mistake, GPQA-D, **HotpotQA** (7,405) | Degradation counts: e.g., HotpotQA Sonnet DISC 109 vs CoVe 224. A binary judge gate cuts degradation (BBM Sonnet 8 vs 75) | Gated correction reduces harm. Single-agent; no fault injection |
| **Detection Without Correction**, arXiv:2605.27559v1, Nilayam, Ramanna, Tumbade (ServiceNow) [PFT] | Debate (3 × 5) and self-correction; **GSM8K**, MATH-500, GPQA-D, AIME | P(detect-and-miscorrect ∣ detect) 53–94% across 14 cohorts. Correct→changed is < 2% of detection events *(summary)* | Detection ≠ correction; natural errors only; no gating policy evaluated |
| **Runtime monitoring**, arXiv:2606.29026v1, Sakib, Das [PFT] | MCQ agents exchange reasoning; judge picks final | "Negative impact" (correct→wrong) counts, e.g., networking Gemma-2 +5 / −6 | Net harm can be negative. No CIs or injection |
| **Delayed verification**, arXiv:2606.27409v2, Itkin (title on arXiv: "Delayed Verification in Multi-Agent LLM Systems: Stability of a Consensus Model and Coherence-Based Corrector Placement") [PFT] | Theory plus small debate studies | Correct→wrong not measured | Corrector placement; tangential |
| Verify-repair loops, arXiv:2607.17641 [SR]; self-correction as feedback control, arXiv:2604.22273 [SR]; Stechly et al. self-verification limits, arXiv:2402.08115 [SR]; Huang et al. 2310.01798 (P0) [SR] | — | Reported (snippets) that changing an initially correct answer is usually harmful | Not read; do not cite numbers |

**Synthesis:** that a verifier or corrector can turn correct answers into wrong ones, and that gating reduces this, is **established** in single-agent and debate settings. Our E0 finding (rewriting verifier lowers TSR by .103) is consistent with it and is not novel by itself. What we did not find is degradation measured **under controlled, validated faults with a placebo floor**, separating harm on clean candidates from failure to catch corrupted ones in the same chain.

### 2.4 Adaptive verification and budget-constrained recovery

| Work | Setting | Budget | Clean-damage accounting | Relevance |
|---|---|---|---|---|
| **SeVRA**, arXiv:2606.19808v1, Dip, Zhou, Zhang (Virginia Tech); code github.com/Sajib-006/SEVRA [PFT] | **Single agent** (Qwen3-4B); learned gates; MATH500, **GSM8K**, CSQA | Hard per-request token caps; realized tokens measured; no latency or money | **Harmful flips reported** (e.g., MATH500 always-verify 2.2% vs selective 1.0%) | Closest to direction C. Argues recovery must be compared with a **tuned initial-budget baseline**: the long base (76.0%) matches selective verify (76.3%) at fewer tokens. We adopt this as a required baseline for E5/E6 |
| **AVA**, TMLR 2026, Patel; code github.com/llmsresearch/AVA [ABS; OpenReview blocked] | Single agent; GSM8K, MATH, **HotpotQA**, **HumanEval** | Budgeted compute allocation; verification cascades | Not known | Same datasets as ours; budget-aware verification for a single agent. Full text not read |
| BAVAR, "Strategic Verification for Long-Running LLM Agents" (MDPI) [SR]; BudgetVerify arXiv:2609.33052 [SR]; BMA-GAI arXiv:2609.34322 [SR]; heteroskedastic budgeted verification arXiv:2606.15841 [SR] | Budgeted verification | — | — | Not read |

**Synthesis:**
- **Established:** budget-aware *selective verification* for a single agent, including harmful-flip accounting (SeVRA) and adaptive allocation (AVA).
- **Not found:** budget-constrained recovery across *inter-agent* faults in a multi-agent pipeline, with measured server-side costs, clean-damage accounting and validated fault ground truth. This is still a **candidate gap**, and a narrower one than in P0.

### 2.5 Observational communication-failure studies

**"Understanding Communication Failures in Multi-Agent LLM Systems"**
- Pitre, Hou, Fang, Ramakrishnan, Wang. arXiv:2610.32060v1, 23 Oct 2026. [PFT]
- **Design:** an observational study (no injection) of 3,211 failed debate trajectories over 8 datasets, including **HotpotQA**.
- **Findings:**
  - Recovery/correction failures appear in 94.9% of failed trajectories.
  - Retrieval cuts failure from 74.6% to 36.4% on HotpotQA and MuSiQue.
  - Benjamini–Hochberg correction over 252 tests *(summary)*.
- **Implication:** observational context, kept apart from our controlled sets (MAST rule).

### 2.6 Offline learning from logged recovery decisions (for E5/E6 design only)

All of these are [SR]; nothing was read.
- Off-policy evaluation of LLM health coaching with behaviour-propensity reconstruction, arXiv:2510.17173.
- Turn-level importance sampling for multi-turn agents (SORL; snippet only).
- SNIPS-corrected logged anchors, May 2026 (snippet only).

**Implication:** logging the behaviour policy's action probabilities at decision time avoids reconstructing them later. This is reflected in `docs/p6_preregistration.md` §12.

## 3. What changed since P5

1. **Paired fault injection in planner→worker→verifier chains, with task-clustered bootstrap, sign-flip tests and Holm, is published** (2610.15459). Our statistical design is standard practice.
2. **Corrupted upstream messages flipping correct answers on HotpotQA is published** (2609.36855). The direction of H1/H2 is expected.
3. **Deterministic programmatic injection is peer-reviewed** (AgentChaos, ASE '26), and deterministic single-unit corruption with paired runs exists for single agents (2604.16706).
4. **Harmful self-correction and gated correction are established** for single agents (DISC, SeVRA, Detection-without-correction).
5. **Budget-aware selective verification for single agents exists** (SeVRA, AVA). SeVRA's "tune the initial budget first" baseline becomes mandatory for any future recovery claim.
6. **Still not found:**
   - A semantic-preserving **placebo** used as the reference arm for message-level fault effects in MAS. SCG names the confound; no paper read uses the placebo arm.
   - **Ground-truth-validated, type-matched deterministic** factual corruption of typed inter-agent message fields.
   - A within-chain **location contrast** (planner→executor vs executor→verifier) under a common placebo reference.
   - Multi-agent **budget-constrained recovery** with measured costs and clean-damage accounting.

## 4. Open reading debt (before any paper draft)

- The **AVA** full text (OpenReview was blocked).
- The **Replay Fidelity** full text (HTML 404, PDF undecodable).
- The unread verbatim parts (summary-marked numbers) of 2610.15459, 2609.36855, SeVRA, DISC and SSCBench.
- **MAST and MultiAgentBench venues** must be confirmed on the proceedings sites.
- The [SR] items in §2.3, §2.4 and §2.6.
