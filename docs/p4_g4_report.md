# Gate G4 report: P4 fault operators F1/F2 and development-only injection pilot

Date: 2026-12-02 (UTC). **Decision: G4 PASS.**

The criteria are those of the P4 authorization §12, mapped to the protocol checks in `docs/p4_fault_protocol.md` §7, which were frozen before any branch ran. **No minimum degradation is required**, and none was applied.
- Results: `docs/p4_pilot_results.md`.
- Timings: `docs/block_tracking.jsonl`.

## 1. Acceptance criteria

| # | Criterion | Evidence | Status |
|---|---|---|---|
| G4.1 | Implemented operators are deterministic | Operator unit tests run each operator twice on identical inputs and require byte-identical proposals. `inject-audit` re-plans every branch and reproduces the manifest byte for byte (`deterministic_replan: true`) on both the mock and real namespaces | **PASS** |
| G4.2 | Structural validation passes | 73/73 executed injected branches and 36/36 placebo branches re-validate against the message schema. Delivered hashes are recomputed by `Message.derive` | **PASS** |
| G4.3 | Semantic validation is independently supported | Evaluator-side validator, never an LLM: GSM8K reference-annotation recompute; HotpotQA gold supporting titles and answer; HumanEval canonical solution in the pinned sandbox; the unchanged task evaluators for corrupted answers. 73/73 carry validator evidence. 125 candidate mutations were rejected as invalid before execution. Manual review covered 73/73 | **PASS** |
| G4.4 | Unsupported combinations are explicitly excluded | HumanEval F1 at L1/L2 and F2 at L2 are `excluded_by_protocol` (36 branches = 6 code sources × 6 cells). The audit asserts that no excluded cell was executed | **PASS** |
| G4.5 | Original task and ground truth unchanged | Tasks and references sha256 match the manifest. E0 `audit` still ok after P4 | **PASS** |
| G4.6 | Original messages are immutable | 18 source-trace sha256 values are unchanged. The original-message hash is re-verified per branch. Every replayed upstream message matches the source hash. Mutations are new messages (new ID and hash, parent = original) | **PASS** |
| G4.7 | Replay lineage is valid | 145/145 branches: `replay_of`, `replay_at_message_id`, a single `fault_injected` event with the original and delivered hashes, and parent linkage. 145/145 receivers saw exactly the delivered message | **PASS** |
| G4.8 | No fault labels leak into prompts | 216 agent contexts: 0 hits for fault types, branch IDs, seeds, the transform name and validator strings; 0 hits for 18 long reference strings. The isolation test now also guards `injection/` against importing evaluators | **PASS** |
| G4.9 | Regression tests pass | `make test` **261 passed, 0 skipped**. `make lint` clean | **PASS** |
| G4.10 | Docker validation status accurately reported | Root cause found (Docker Desktop Resource Saver) and reproduced. Probe fixed without weakening it. `pytest -m docker` 14/14, run with the VM asleep at start (D-037a) | **PASS** |
| G4.11 | Mock injection audit passes | `p4_dev_pilot/70ae8cfec04e`: audit ok; known-expected behaviour checks E1–E5 all pass (290 checks); resume executes 0 | **PASS** |
| G4.12 | Development-only real-model validation completed | `p4_dev_pilot/bb5390a49a69`: 145/145 branches, 216 calls, counter Δ 216 = calls, audit ok, resume no-op | **PASS** |
| G4.13 | No held-out or main-candidate task used for operator development | Sources are the 18 `prompt_dev` tasks only: 0/42 held-out and 0/300 main-candidate IDs. Operator code was developed against dev traces only | **PASS** |

## 2. Propagation measurability

The authorization requires reporting when propagation cannot be measured reliably:
- **F2:** measurable (signature in 19/40 branches).
- **F1:** **not reliably measurable** under the full-task-context design. It was unmeasurable in 11/33 branches and had no signature in 20/33, largely because the executor re-derives deleted facts from the task.
- **F2 L2 S2:** the "not propagated but wrong" category conflates a failed repair with an unrelated error.

Recommended revisions are in `p4_pilot_results.md` §7: a restricted-context F1 variant, a repair-outcome category, and placebo replicates. They need a protocol revision before P5.

## 3. Deviations

1. **The 15 s `/metrics` sampler did not start** (wrong script path). Background-traffic evidence for B05 is the before/after counter: Δ = 216, exactly our calls. Preflight showed 0 running and 0 waiting, and no QuotaShift process.
2. **One implementation refinement before any branch ran:** distinct replacement titles for S2 entity swaps. It is logged in protocol §9.
3. **The reference-canary search was added to `inject-audit` during B04.** It was applied to both namespaces.
4. **D-033 not updated from the paper:** no copy was provided, and nothing was downloaded (D-039).
5. **The `p3-g3-pass` tag and P3 commits were pushed earlier on 2026-12-01**, at the user's explicit request. `docs/progress.md` P3 text that says "not pushed" reflects the state at G3 time.

## 4. Gate decision

All G4 criteria pass. Local commit and annotated tag `p4-g4-pass`. **Not pushed.** P5 and main experiments are not started.
