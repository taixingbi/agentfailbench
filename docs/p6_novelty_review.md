# P6 novelty review (P6-B02)

Date: 2026-12-02. Inputs:
- `docs/p6_literature_update.md` (P6);
- `docs/literature_review.md` and `docs/novelty_matrix.md` (P0/P5, unchanged).

Tags follow those documents. **"Candidate gap" means not found in the searched literature. It is not a proven absence, and no gap rests on our using a different dataset.**

## 1. Updated novelty matrix (P6 additions)

| Work | Setting | Message-level injection | Corruption validity vs ground truth | Placebo / semantic-preserving arm | Identity / clean replay | Location contrast | Verifier-induced C→I | Budget / cost | Statistics |
|---|---|---|---|---|---|---|---|---|---|
| When Messages Go Wrong, 2610.15459 [PFT] | MAS, Planner→Worker→Verifier→Decision; web, SWE | Yes (semantic corruption, partial, stale, timeout, non-delivery) | Applied-ness verified against the trace; content truth not stated | **Not stated** | Matched clean | Boundaries I2–I4 | Not measured | Not reported | Task-clustered bootstrap, sign-flip, Holm, 3 reps |
| Upstream Override, 2609.36855 [PFT] | 2-agent draft→review; HotpotQA and others | Yes, LLM rewrite (minimal edit) | Labelled wrong vs gold; LLM audit | **Not stated** | Hidden-message baseline | No | C→W counted (receiver) | Not stated | McNemar, paired bootstrap, TOST |
| Minimal Repair Families, 2608.29228 [FT] | 4-agent fork-join; arithmetic | Yes, deterministic numeric | Exact executor | No (distractor event only) | Clean-message restoration | No | No | Replay-call counts | DAG bootstrap |
| AgentChaos, 2608.06790 (ASE '26) [PFT] | MAS + single; HumanEval, MATH-500, … | Yes, deterministic, transport/content-level | Trigger verification only | No | With/without | Per step | No | Call counts | 3 seeds, no tests *(summary)* |
| Tool-use validity, 2604.16706 [PFT] | Single agent | Tool argument, deterministic | Deterministic validator | Negative-control stratum | Paired clean | No | No | No | McNemar, cluster bootstrap |
| SSCBench, 2610.11514 [PFT] | Single agent, τ-bench | Tool observations | Fault contracts, revealability witness | No | Clean-solved gating | No | No | No | Wilson, cluster bootstrap |
| SCG/SLIC, 2607.18255 [PFT] | 3–4 agent workflows | LLM hallucination, 3 severities | Rubric | No (redundancy confound named) | LOO / C3 reruns | Per node | No | API-call savings | Rank agreement |
| DISC, 2606.21724 [PFT] | Single-agent loop; HotpotQA | No | — | No | — | — | **Degradation counts** | API calls | Bootstrap CIs |
| SeVRA, 2606.19808 [PFT] | Single agent; GSM8K, MATH | No | — | No | — | — | **Harmful flips** | **Hard token caps, measured tokens; tuned-budget baseline** | — |
| AVA, TMLR 2026 [ABS] | Single agent; GSM8K, MATH, HotpotQA, HumanEval | No | — | No | — | — | Unknown | Budgeted allocation | Unknown |
| **MultiAgentFailBench (frozen P6 design)** | 3-agent chain planner→executor→verifier; GSM8K, HotpotQA | Deterministic, typed fields (F1, F2), 2 severities | **Reference-validated per branch; type-matched QA swaps** | **3 whitespace placebo variants (primary reference arm)** | Seed-matched identity branches (replay fidelity) | **L1 vs L2 in one chain** | **Clean and faulted, both denominators** | Server-reported calls and tokens; E5/E6: hard budgets | Task-level paired sign-flip, cluster bootstrap, Holm |

## 2. Contribution classification

### 2.1 Established, so used as method and not claimed

| Element | Prior evidence |
|---|---|
| Paired clean vs faulted execution of the same instance | ErrPropBench, 2610.15459, 2609.36855, 2604.16706, CAR, ReplayRCA |
| Message-level injection in a planner→worker→verifier chain | 2610.15459 |
| Deterministic, programmatic injection | AgentChaos (peer-reviewed), 2608.29228, 2604.16706, AES |
| Task-clustered bootstrap, sign-flip permutation, Holm | 2610.15459, 2604.16706 |
| Corrupted upstream messages override correct downstream answers (HotpotQA) | 2609.36855 |
| Correctors and verifiers damage correct answers; gating reduces damage | DISC, SeVRA, 2605.27559, 2606.29026, E0 (ours, consistent) |
| Replay-fidelity controls are necessary | Pakhomov & Nijkamp, 2611.11216 |
| Redundancy confounds removal-based attribution | SCG/SLIC |
| Budget-aware selective verification for a single agent, with harmful-flip accounting | SeVRA, AVA |
| Observational MAS failure taxonomies | MAST, Who&When, 2610.32060 |

### 2.2 Candidate gaps (not found; to be framed as such)

| # | Candidate gap | Why it may be a contribution | Risk to the claim |
|---|---|---|---|
| G1 | **Placebo-referenced fault effects** for inter-agent messages: the primary contrast is fault vs a matched semantic-preserving perturbation of the same message, with clean-vs-fault and clean-vs-placebo reported separately | Our P5 pilot shows identity replay understates input-perturbation noise (36/36 vs placebo correctness change .099). Prior MAS injection papers read here compare with clean or identity only | **Methodological refinement, not a headline.** A placebo arm may exist in work not found. Whitespace is a narrow placebo family |
| G2 | **Reference-validated, type-matched deterministic factual corruption** of typed message fields, with per-branch validity evidence and invalid-candidate accounting | 2610.15459 (content truth not stated), 2609.36855 (LLM rewrite) and AgentChaos (structural) lack per-branch ground-truth validity of a *factual* change | Incremental. 2604.16706 and 2608.29228 are deterministic with ground truth, but single-agent or arithmetic-only |
| G3 | **Location contrast within one chain under a common placebo reference** (planner→executor vs executor→verifier), plus verifier-induced degradation measured on clean and faulted branches alike | 2610.15459 varies boundary but has no placebo and no verifier C→I. 2609.36855 has 2 agents | Effect direction is expected. The contribution is the measurement design and its separation of channels, not the existence of an effect |
| G4 | **Budget-constrained selective recovery across inter-agent faults** with measured server costs, clean-damage accounting, a tuned-initial-budget baseline and validated fault ground truth | Single-agent work (SeVRA, AVA) and MAS injection work do not combine these | **Not tested in the P7 confirmatory study.** It remains the ultimate objective (E5/E6) and must beat SeVRA's tuned-budget baseline |

### 2.3 Withdrawn or downgraded claims

- **Counterfactual replay, paired design, trace-level propagation:** remain "covered" (P0), and are now also covered for MAS message faults.
- **"Verifier harms correct answers":** downgraded from a possible finding to a known phenomenon. Our claim, if any, is its size **under controlled faults, relative to placebo**.
- **Cross-domain coverage:** dataset choice is not a contribution (authorization §6).

## 3. Consequences for the frozen protocol

1. The primary estimand is the **fault-vs-placebo** paired contrast (G1). Clean-vs-fault and clean-vs-placebo are reported separately and never subtracted.
2. Branch-level validity evidence and invalid-candidate counts are reported for every primary cell (G2).
3. Verifier transitions are reported for identity, placebo and fault branches (G3).
4. A future recovery claim requires a tuned-initial-budget baseline and a matched-compute resampling baseline (G4; SeVRA lesson). This is recorded in the preregistration §12 data-collection design.
5. Paper framing: the contribution is "a placebo-controlled, validity-audited measurement protocol and its confirmatory application". It is not "the first fault-injection study of multi-agent LLMs".
