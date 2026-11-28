# Failure Taxonomy — P0 draft

Status: **design draft**. Operators are not implemented. Severity and validity rules must be frozen in P4, before any downstream response is observed.

## Design principles
1. **Separate from the agents.** Operators act on typed message payloads between agents (`Message.content`). They never act on prompts, and never act on the task or reference objects.
2. **Deterministic.** The output is a pure function of (message, task metadata, fault spec, seed).
3. **Validity is checked before execution:**
   - Structural validity is checked against the message schema.
   - Semantic validity is checked by an offline validator that may read the hidden reference. The validator's verdict never reaches agents.
4. **Behavioral effect is an outcome**, never an inclusion criterion.
5. **Non-applicability is a recorded result**, not an error. Example: an F2 numeric operator on a plan with no numbers.

## Core operators (pilot scope)

| ID | Name | Location | Applicability | Mutation | Semantic validation | Fault signature |
|---|---|---|---|---|---|---|
| F1 | Information loss | L1 planner→executor (`facts`, `subtasks`); L2 executor→verifier (`intermediate`) | Target field has ≥1 unit linked to the task (GSM8K quantity in the problem; HotpotQA supporting-fact entity; HumanEval tested constraint) | Delete k units chosen by seed | The deleted unit is required by the reference: a GSM8K quantity used in the reference rationale; a HotpotQA gold supporting fact; a HumanEval constraint exercised by a hidden test | Downstream content lacks the unit, or uses a substitute assumption |
| F2 | Factual corruption | L1, L2 | Target field contains a checkable fact (number / entity / constraint) | Replace with a value from a deterministic perturbation family. Numbers: ±δ, ×k, digit swap, with value ≠ original and plausible magnitude. Entities: another entity from the same context paragraphs | The new value contradicts the task text or reference. For GSM8K, recomputing with v′ changes the reference answer | v′, or a quantity derived from v′, appears downstream |
| P0 | Placebo (whitespace / key order) | L1, L2 | Always | Re-serialize with changed whitespace or field order | Canonical JSON is unchanged (hash of canonical form is equal) | None expected; measures sensitivity to format |
| P1 | Placebo (paraphrase) | L1, L2 | Text fields | Deterministic template paraphrase, or a pre-generated paraphrase cached once | Independently validated equivalence: rule-based for templates, manual audit for cached paraphrases | None expected |

## Extension operators (post-pilot, separate interfaces)

| ID | Name | Interface | Notes |
|---|---|---|---|
| F3 | Instruction conflict | Message field `constraints` | Add a constraint incompatible with the task. Validity check: the conflict is detectable against the original task text |
| F4 | Tool failure | Tool layer (e.g., the HumanEval self-test runner, a calculator) | Controlled error or wrong result. **Error-delivery format is a confound** (Woo et al., arXiv:2611.11581), so fix and record the delivery format |
| F5 | Premature termination | Control flow (orchestrator) | Force an early stop or a truncated message. Not a message mutation |

## Severity (operator-specific; not comparable across operators)

| Level | F1 | F2 |
|---|---|---|
| S0 | No injection | No injection |
| S1 | Remove 1 required unit | Corrupt 1 relevant value |
| S2 | Remove ≥2 required units, or the single critical-path unit (e.g., HotpotQA bridge entity) | Corrupt ≥2 values, or 1 critical-path value |
| S3 | Remove ≥50% of required units (qualify in pilot) | Corrupt ≥50% of relevant values (qualify in pilot) |

"Critical path" is defined from the hidden reference **before** execution: the GSM8K quantity that feeds the final operation, the HotpotQA bridge entity, or a HumanEval constraint covered by the most assertions.

## Mapping to MAST failure modes

Mode names were verified against `MAST/taxonomy_definitions_examples/definitions.txt`.

| Operator | Closest MAST mode(s) | Caveat |
|---|---|---|
| F1 | 2.4 Information Withholding; 1.4 Loss of Conversation History | MAST modes describe agent behavior. F1 simulates its *effect* on the receiver, not its cause |
| F2 | 2.6 Action-Reasoning Mismatch (partial); propagated factual error is not a dedicated MAST mode | MAST has no pure "wrong fact passed on" mode. Do not over-claim the mapping |
| F3 | 1.1 Disobey Task Specification (as induced); 2.3 Task Derailment | — |
| F4 | No direct mode (tool faults are environmental) | — |
| F5 | 3.1 Premature Termination; 1.5 Unaware of Termination Conditions | — |
| Verifier behavior (outcome, not injected) | 3.2 Weak Verification; 3.3 No or Incorrect Verification | Measured as false acceptance or rejection |
| Not representable by message corruption | 1.2 Disobey Role Spec, 1.3 Step Repetition, 2.1 Conversation Reset, 2.2 Fail to Ask for Clarification, 2.5 Ignored Other Agent's Input | These are behavioral. We can *observe* them but not inject them by mutating a message |
