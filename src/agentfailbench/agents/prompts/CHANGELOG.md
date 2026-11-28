# Prompt revision history

Every prompt revision is logged here, with its reason and the evidence behind it. A version's files
are never edited after use. A revision is a new file set with a new version identifier. Hashes are
`AgentSpec.prompt_hash`, which for v1+ covers the template and the answer-format lines.

| Version | Status | Date | Roles | Reason | Evidence |
|---|---|---|---|---|---|
| `v0` | skeleton | 2026-11-27 | planner, executor, verifier, single | P1 infrastructure prompts that exercise the pipeline | none (not research prompts) |
| `v1-draft.1` | **unqualified** | 2026-11-28 | planner, executor, verifier, single, self_refine | First research draft: role responsibilities, key order with reasoning before answer, per-domain answer-format line, no-fence instruction | none. Written offline with no model run. Effectiveness is unknown. |

## v1-draft.1 design notes

- **Contract.** The output keys and types are the P1 message schemas (`PlanContent`, `CandidateContent`, `VerdictContent`), unchanged. Parsing is unchanged (strict, D-009). Key order puts the reasoning before the answer, because the models generate JSON left to right.
- **Visibility.** The same as v0: the executor sees the task and the plan, the verifier sees the task and the candidate, and the single agent sees the task only. The planner prompt does not mention a verifier, because the B2 baseline has none.
- **No audit instruction.** The executor is told to carry out the plan. It is told neither to trust nor to cross-check the plan. Detecting a corrupted upstream message has to be a property of the model, not something the baseline prompt induces, because instructing detection is a recovery mechanism (E5).
- **The verifier is told to check against the task**, not against the executor's claims. That is its role in B3.
- **Answer formats** match the evaluators: a GSM8K numeric value, the HotpotQA short span, and a HumanEval full function definition (the code evaluator also accepts the first fenced block, `evaluators/code.py`).
- **No reference data.** The prompts contain no task-specific content and no references. A contract test enforces this.

## Qualification protocol (G03, not yet run)

Tuning uses only the prompt-development subset of the pilot (`data/manifests/pilot_prompt_dev_subset.json`), with a fixed cap of **3** revisions (`v1-draft.2` … `v1-draft.4`). Each revision gets a row in the table above with its measured invalid-output rate and accuracy on the dev subset. The held-out pilot qualification subset is never used for tuning. Once the drafts are qualified, the chosen draft is copied verbatim to `v1` (status `qualified`) before E0.
