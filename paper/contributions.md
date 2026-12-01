# Candidate Contributions — P0 assessment

All overlap claims cite `docs/literature_review.md`, which records the verification level of each source.

## Direction A — Cross-domain controlled failure injection

**Claim it would make:** a benchmark of controlled, validated fault injection across math, code and QA.

**Existing overlap: high.**
- MAS-FIRE: 15 fault types; HumanEval, WikiTQ and WebShop; 3 frameworks.
- Huang et al.: 4 tasks, 6 systems.
- ErrPropBench-10: 10 QA/knowledge settings, 6 topologies.
- AES: deterministic proxy injection, planner/worker/aggregator, role and location effects.

**What remains:**
- Per-injection *semantic* validation against hidden references. MAS-FIRE checks structure only, and ErrPropBench explicitly does not verify that injections succeeded.
- Placebo controls for inter-agent messages.
- Repeated trials with task-clustered CIs. MAS-FIRE and AES are single-trial.

These are real methodological improvements, but a reviewer will likely see them as **incremental**: "MAS-FIRE / AES done more carefully".

**Uncertainty:** low. The overlap is verified from full or partial text.

## Direction B — Counterfactual trace-level propagation

**Claim it would make:** paired clean/corrupted replay measuring where and how faults propagate.

**Existing overlap: very high.**
- ErrPropBench-10 / REPA (23 Nov 2026) does exactly this: paired Origin/perturbed execution with node-level discrepancy and a fitted propagation model. Its six topologies are a superset of ours.
- CAR, AgenTracer, EDGE and ReplayRCA all use executed counterfactual replay.
- Hallucination Snowball measures per-stage propagation.

**What remains:**
- A clean-vs-clean replay **noise floor**. Not found in MAS injection work. Pakhomov & Nijkamp (2611.05650) show that replays diverge unless RNG state is restored.
- Deterministic fault signatures instead of an LLM observer.

These are measurement refinements, not a standalone paper.

**Uncertainty:** low. **Do not lead with B.**

## Direction C — Resource-constrained recovery with matched-budget baselines

**Claim it would make:** under fixed, measured extra-inference budgets (calls, output tokens, wall-clock), compare recovery-allocation policies for multi-agent workflows hit by validated message faults. Compare against an equal-budget single-agent resampling baseline. Count damage to clean tasks (correct→wrong).

**Existing overlap: partial.**
- Self-Healing Orchestrators (2606.01416) runs a matched recovery-budget sweep, but with notable limits:
  - single-agent, synthetic tool faults;
  - budget matched on **attempts only**;
  - call-count proxy cost and simulated latency;
  - no CIs (per summary).
- ErrPropBench restricts repair to **one node** and reports a token-cost ratio for REPA-RAG. There is no sweep across budget levels and no matched-compute baseline. Its single-agent baselines are stated to be *not* token-matched.
- Hallucination Snowball prescribes where to place verification, but not under measured cost.
- BAGEN covers budget *awareness*, not recovery allocation.

**What appears open:**
1. Equal-budget comparisons across **several resource dimensions measured on a real server**, with a cost–reliability Pareto frontier.
2. **Matched-compute single-agent resampling or voting** as the baseline that recovery policies must beat. The literature (§2.4) suggests this baseline is strong, so a null result is informative.
3. **Clean-task damage accounting:** recovery triggered on clean runs, correct→wrong transitions, and wasted budget.
4. Doing this across math, code and QA, with deterministic validated faults, so recovery targets are known (an oracle-localization upper bound is possible).

**Uncertainty: medium.**
- The field moves weekly. ErrPropBench's authors, or Self-Healing follow-ups, could extend into this space.
- I did not read the second half of the Self-Healing paper verbatim.
- At 7B scale, recovery gains may be small. Gains could also be dominated by "just resample". That would still be a publishable negative result, but it changes the story.

## Recommendation

Make **C the primary research question**. Treat **A and B as enabling methodology** (validated operators, placebo, noise-floor-calibrated paired replay), credited as rigor rather than novelty.

**Proposed RQ:**
> When a multi-agent LLM workflow receives a validated inter-agent fault, how should a fixed, measured recovery budget (calls / output tokens / latency) be allocated? Does any deployable allocation policy beat spending the same budget on plain single-agent resampling, once damage to clean runs is counted?

**Consequences for the plan:**
- E6 (and E5) become the main experiments.
- E1–E3 shrink to a characterization study sized to give E6 its fault conditions. The current 18,000-branch E1–E3 matrix is probably larger than needed. Size it from pilot power analysis instead.
- E4 (topology) becomes optional and secondary. ErrPropBench and MultiAgentBench already cover topology breadth.

## Title

The current title, "MultiAgentFailBench: Controlled Failure Injection for Multi-Agent LLM Systems", foregrounds the contribution that is **most** covered (MAS-FIRE uses nearly the same framing).

Suggested alternatives (keep MultiAgentFailBench as the artifact name):
- *Recovery on a Budget: Equal-Resource Evaluation of Failure Recovery in Multi-Agent LLM Workflows*
- *MultiAgentFailBench: Budget-Matched Evaluation of Failure Recovery in Multi-Agent LLM Systems*

**Do not write result claims until there is evidence.**
