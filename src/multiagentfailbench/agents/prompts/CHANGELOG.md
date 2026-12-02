# Prompt revision history

Every prompt revision is logged here, with its reason and the evidence behind it. A version's files
are never edited after use. A revision is a new file set with a new version identifier. Hashes are
`AgentSpec.prompt_hash`, which for v1+ covers the template and the answer-format lines.

| Version | Status | Date | Roles | Reason | Evidence |
|---|---|---|---|---|---|
| `v0` | skeleton | 2026-11-27 | planner, executor, verifier, single | P1 infrastructure prompts that exercise the pipeline | none (not research prompts) |
| `v1-draft.1` | **unqualified** | 2026-11-28 | planner, executor, verifier, single, self_refine | First research draft: role responsibilities, key order with reasoning before answer, per-domain answer-format line, no-fence instruction | none. Written offline with no model run. Effectiveness is unknown. |
| `v1-draft.2` | **unqualified** | 2026-12-01 | all (same five) | G03 revision 1 of 3. (a) Math answer-format line: the answer must be a JSON *string* in quotes, with the wrong form shown. (b) Every role: "start your response with "{" and end it with "}"". Nothing else changed. | v1-draft.1 on the 18 dev tasks (`p3_prompt_dev_v1d1`, ns `ca43eb36748c`, strict_json, 156 calls): invalid 26.3%. Math 36/48 schema violations, all `"answer"` emitted as a JSON number. Code 5/54 no-JSON (the single agent dropped the outer braces). QA, planner and verifier 0%. **v1-draft.2** (ns `2493fda3c758`, 162 calls): strict_json invalid 5.6% (9, all `single`: object closed after `reasoning`, or a stray `}`). With server_json_schema (ns `8a3ea0f24ceb`): 0.0% invalid; dev TSR B0/B1/B2/B3 .67/.67/.56/.56. **Selected for E0 with server_json_schema (D-032).** |
| `v1` | **qualified** | 2026-12-01 | all (same five) | G07-B02 promotion of `v1-draft.2` for E0 (D-035). The files are byte-identical copies; only the version identifier (file names) differs. Qualified for E0 with `server_json_schema` only. This is not the P6 research freeze. | `cmp` identical for all six files. `AgentSpec.prompt_hash` equal to v1-draft.2 for every role (`tests/unit/test_prompt_contracts.py::test_v1_is_byte_identical_to_v1_draft_2`). Evidence is that of `v1-draft.2` above. |
| `v1-p8x` | **exploratory** | 2026-12-02 | single (new `single_strong_p8x`); planner, executor, verifier are the unchanged `v1` files (identical hashes) | P8 exploratory set (D-054). Adds a strong plan-solve-check single agent for the topology comparison. Separate P8 prompts `verifier_detect_p8x` (detection-only verdict + prompted confidence) and `scorer_p8x` (Yes/No logprob score) are used by `experiments/p8_signals.py`, not by a prompt set. Never used by a confirmatory config. | none before P8; written offline, no model run, no tuning |

## v1-draft.1 design notes

- **Contract.** The output keys and types are the P1 message schemas (`PlanContent`, `CandidateContent`, `VerdictContent`), unchanged. Parsing is unchanged (strict, D-009). Key order puts the reasoning before the answer, because the models generate JSON left to right.
- **Visibility.** The same as v0: the executor sees the task and the plan, the verifier sees the task and the candidate, and the single agent sees the task only. The planner prompt does not mention a verifier, because the B2 baseline has none.
- **No audit instruction.** The executor is told to carry out the plan. It is told neither to trust nor to cross-check the plan. Detecting a corrupted upstream message has to be a property of the model, not something the baseline prompt induces, because instructing detection is a recovery mechanism (E5).
- **The verifier is told to check against the task**, not against the executor's claims. That is its role in B3.
- **Answer formats** match the evaluators: a GSM8K numeric value, the HotpotQA short span, and a HumanEval full function definition (the code evaluator also accepts the first fenced block, `evaluators/code.py`).
- **No reference data.** The prompts contain no task-specific content and no references. A contract test enforces this.

## Qualification protocol (G03, run 2026-12-01; see `docs/p3_gpu_qualification.md`)

Tuning uses only the prompt-development subset of the pilot (`data/manifests/pilot_prompt_dev_subset.json`), with a fixed cap of **3** revisions (`v1-draft.2` … `v1-draft.4`). Each revision gets a row in the table above with its measured invalid-output rate and accuracy on the dev subset. The held-out pilot qualification subset is never used for tuning. Once the drafts are qualified, the chosen draft is copied verbatim to `v1` (status `qualified`) before E0.
