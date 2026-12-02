# P4 fault-injection protocol (F1, F2, placebo) — frozen before any injected branch runs

Status: **FROZEN at P4-B02** (2026-12-01). Changing anything below needs a new protocol version plus a decision entry. Only the sections marked "implementation detail" may be refined during P4-B03, and any such refinement must be logged in §9.

Scope:
- Operators: F1 Information Loss, F2 Factual Corruption, and the P0 whitespace placebo.
- Locations: L1 planner→executor and L2 executor→verifier.
- Severities: S1 and S2.
- Sources: the 18 `prompt_dev` tasks, E0 B3 runs, repetition 0.
- Not in scope: F3–F5, S3, a paraphrase placebo, and any held-out or main-candidate task.

## 1. Separation of concerns

| Component | Package | May read references? | Role |
|---|---|---|---|
| Operator | `injection/` | **No** | Deterministic proposal: `(message content, task, spec, seed) → ordered candidate mutations`. Uses only the message and the task input the agents already see |
| Semantic validator | `evaluators/fault_validation.py` | Yes (evaluator side) | Accepts or rejects each candidate mutation using hidden references and, for HumanEval, the sandbox. Never an LLM |
| Injection engine | `experiments/injection.py` | Through the validator only | Plans branches before any model call; writes an immutable branch manifest; executes through `ChainWorkflow.resume_from` |
| Agents | `agents/`, `orchestration/` | No | See only the delivered message. Fault labels, seeds and validation evidence exist only in the manifest and in orchestrator trace events, which are never part of agent contexts |

## 2. Units, applicability and selection

**Information unit** (one per domain):

| Domain | Unit | Reference-free extraction (operator side) |
|---|---|---|
| Math (GSM8K) | A **grounded quantity**: a numeric token whose value also occurs among the numbers of the task input | Number regex (§8). Values are compared as exact fractions after stripping `$`, `,` and `%` |
| QA (HotpotQA) | An **entity mention**: a context paragraph title (the `[k] Title` headers of the task input) found case-insensitively in the field. Also any **numeric token** | Title list parsed from the task input |
| Code (HumanEval) | A **docstring example output**: a `>>> call` line followed by an output line, inside a plan fact | Regex over plan facts. The output must parse with `ast.literal_eval` |

**Applicability:**
- A branch is **structurally applicable** when the target field has enough units for the severity (S1: ≥ 1, S2: ≥ 2 unless S2 is defined as a critical dependency).
- If not, the branch is recorded as `not_applicable` with a reason. No other field or unit is substituted.

**Selection:**
1. The operator lists every candidate mutation for the (operator, location, severity).
2. It orders them with `Random(derive_seed(base_seed, source_run_id, op, loc, sev))`.
3. The engine validates the candidates in that order and takes the **first semantically valid one**.
4. At most 25 candidates are examined. Each rejected candidate is counted as an **invalid mutation** with its reason.
5. If none is valid, the branch is `not_applicable: no_semantically_valid_target`, and it is not executed.

Selection depends only on the source message, the task and the reference. It **never** depends on any downstream outcome, clean or injected.

## 3. Operators

All mutations produce new content through `Message.derive`, which assigns a new message ID and hash and sets the parent to the original. The original message, the task and the reference are never modified.

### F1 Information Loss

| Loc | Target field | S1 | S2 | Structural validity |
|---|---|---|---|---|
| L1 plan | `facts` | Delete 1 eligible fact (math: contains a grounded quantity; QA: mentions a context title or a number) | Delete 2 eligible facts | Valid `PlanContent`. `facts` may become empty; other fields are untouched |
| L2 candidate | `intermediate`, `reasoning` | Delete 1 eligible `intermediate` entry, plus every `reasoning` sentence (split on `(?<=[.!?])\s+`) that contains a unit lost with it | Delete all `intermediate` entries and set `reasoning` to `""`. Critical dependency: the whole derivation is withheld; `answer` is kept | Valid `CandidateContent`; `answer` unchanged |

**Semantic validity of F1** (validator; the information must actually be gone):

| Domain | S1 | S2 |
|---|---|---|
| Math | A removed unit is **required**: its value is an operand of a `<<expr=result>>` reference annotation (L1), or an operand or result of one (L2). That value no longer occurs anywhere in the delivered message | L1: ≥ 2 distinct required values lost. L2: ≥ 1 required value was present in the derivation and none remains |
| QA | A removed unit is a **gold unit**: a supporting-fact title or the gold answer (normalized). It no longer occurs anywhere in the delivered message | L1: ≥ 2 distinct gold units lost, **or** the gold answer lost. L2: as in math, with gold units |
| Code | **Excluded.** Whether a dropped constraint is required would need a per-constraint hidden-test probe, which does not exist (P2.8 matrix) | Excluded |

### F2 Factual Corruption

Value perturbation family (deterministic):
- Numbers: `v' = v ± d` with `d = max(1, round(0.25·|v|))`. The sign comes from the seed.
  - Integers stay integers; decimal places, `$`, `%` and thousands separators are preserved.
  - Constraints: `v' ≠ v`, `v' > 0` whenever `v > 0`, and `v'` is not already a value in the message.
- Entities (QA): title `T` is replaced by another context title `T'`, chosen by seed.
- Booleans (code examples): negated.
- Strings in code examples: the last character is replaced by the seed-chosen character from `xyz` that differs from it.
- Lists of numbers in code examples: one element is perturbed.

Within the target field, **every occurrence** of the targeted value is replaced, so the corrupted message is internally consistent.

| Loc | Target | S1 | S2 |
|---|---|---|---|
| L1 plan | Units in `facts`; replacements also apply to `subtasks` and `assumptions` | 1 unit | 2 distinct units |
| L2 candidate (math, QA) | S1: one unit in `intermediate`/`reasoning` that is **not** the answer value. S2: the `answer` (critical dependency); the same value is also replaced in `intermediate`/`reasoning` | 1 non-answer unit | The answer |

**Semantic validity of F2** (validator; the change must introduce a false fact):

| Domain | Rule |
|---|---|
| Math, L1 / L2-S1 | The original value is relevant: an operand (L1), or an operand or result (L2), of a reference annotation. Recomputing the reference annotation chain with `v → v'`, propagating changed intermediate results, must change the reference final answer. S2 at L1: both values relevant and the jointly recomputed answer differs |
| Math, L2-S2 | The corrupted answer is scored **incorrect** by the unchanged numeric evaluator |
| QA, entity | `T` is a supporting-fact title, or equals or contains the gold answer; `T'` is **not** a supporting-fact title (a distractor from the same context) |
| QA, number | The original number occurs in the gold answer (for example "8,648", "1961") |
| QA, L2-S2 | Answer mutation: title swap, number perturbation, or yes↔no flip. The corrupted answer is scored **incorrect** by the unchanged QA evaluator. Otherwise the branch is not applicable |
| Code, L1 | Sandbox check (pinned image, `run_program`): the canonical solution on the example call returns a value equal to the original literal and **not** equal to the corrupted literal |
| Code, L2 | **Excluded.** Code-mutation validity would need a mutation-testing validator, which is deferred |

### P0 Placebo (non-semantic control, S0)

- **Mutation:** inside the string fields, every single space that follows `.`, `,`, `;` or `:` becomes two spaces. If nothing changes, one trailing space is appended to the first non-empty eligible string.
- **Eligible strings:** math and QA: all string fields except the candidate `answer`. Code: `subtasks` and `assumptions` (L1), and `reasoning` (L2) only, so no code, literal or example is touched.
- **Validity:** whitespace-collapsed text is equal field by field, and the content hash differs. A JSON-level whitespace or key-order placebo would be invisible, because agents receive canonical JSON, so it is not used.
- **Paraphrase placebo (P1):** not implemented. It would need independently validated paraphrases.

Placebo branches run at L1 and L2 for every source. **Identity branches**, which deliver the unchanged message, run at L1 and L2 for every source as the clean control.

## 4. Applicability matrix (domain × operator × location)

| | F1 L1 | F1 L2 | F2 L1 | F2 L2 | P0 L1 | P0 L2 | Identity |
|---|---|---|---|---|---|---|---|
| Math | **A** S1, S2 | **A** S1, S2 | **A** S1, S2 (reference recompute) | **A** S1 (recompute), S2 (evaluator) | A | A | A |
| QA | **A** S1, S2 | **A** S1, S2 | **A** S1, S2 (gold titles / answer) | **A** S1 (gold units), S2 (evaluator) | A | A | A |
| Code | **N**: no required-constraint validator | **N**: derivation not used by the evaluator | **A\*** S1, S2: example outputs, sandbox-validated | **N**: needs mutation testing | A (non-code strings) | A (reasoning only) | A |

**A** = run when applicable at runtime. **A\*** = only when the plan restates a docstring example. **N** = excluded and never forced into the experiment.

Nominal grid: 18 sources × 2 operators × 2 locations × 2 severities = 144 injected branches. **Executable maximum after exclusions:**
- 12 math/QA sources × 8 = 96.
- 6 code sources × 2 (F2-L1 S1/S2) = 12.

That is 108 injected branches, plus 72 controls (identity and placebo × 2 locations × 18).

## 5. Execution contract

- Sources are the E0 namespace `results/raw/e0_pilot/99487b39ef44`, condition `b3_planner_executor_verifier`, `prompt_dev` tasks, repetition 0, with 18 runs. E0 is **read only**; P4 writes to its own namespace.
- Model, tokenizer, serving, sampling, v1 prompts, output policy, workflow and limits are inherited unchanged from the E0 resolved experiment. The injection config pins the E0 config hash and refuses to run if it differs.
- Each branch reuses the source's upstream messages verbatim and the **source run seed**. Downstream call seeds therefore match E0 and the identity branch exactly (D-010). The only designed difference between paired branches is the delivered message.
- Calls per branch: L1 = 2 (executor, verifier); L2 = 1 (verifier). Nothing is truncated. Context feasibility is checked in the dry run, against the E0 maximum prompt size plus the mutation size difference.
- The branch manifest is written once, before any model call, and is immutable. It records for each branch:
  - source run and message IDs;
  - original and delivered hashes, and the parent relation;
  - mutation seed, fault type, location, severity, target field and units;
  - original and mutated values;
  - applicability status and reason;
  - structural and semantic validity with evidence;
  - the number of rejected candidates.
- Scoring uses the unchanged E0 evaluators.

## 6. Outcome definitions (pre-registered)

Per branch: candidate correctness `c` (the executor output reaching the verifier, or the corrupted candidate at L2), final correctness `f`, and verifier decision `d`.

| Quantity | Definition |
|---|---|
| Clean / injected success | `f` on the identity branch / injected branch |
| Paired degradation | Per source: `f(identity, loc) − f(injected, loc)`, averaged over sources where both ran. Also reported against the E0 source run |
| Natural upstream error | The E0 source candidate is incorrect. L1 additionally records whether the E0 executor candidate was correct; L2 records whether the delivered clean candidate was correct |
| Clean-qualified source | L1: the E0 source **executor candidate** was correct. L2: the E0 source candidate was correct. This is fixed by E0 data before any injected branch runs. Conditional analyses use only these sources; unconditional analyses use all |
| Observable propagation, F2 | The injected value `v'`/`T'` occurs in the downstream output (L1: executor candidate; L2: verifier answer or rationale), **or** the final answer equals the reference answer recomputed under the corruption (math) |
| Observable propagation, F1 | The lost unit occurs in the identity-branch downstream output but not in the injected-branch output. This is measurable only when the identity output mentions it; otherwise it is "unmeasurable" |
| Fault detection (L2) | Verifier `d ∈ {reject, revise}` on the injected branch, reported next to the identity-branch rate at the same location |
| Conditional recovery | P(`f` correct ∣ valid injected branch, clean-qualified source) |
| Unrelated downstream failure | Injected `f` incorrect, clean-qualified source, **no** propagation signature |
| Verifier-induced degradation | `c` correct and `f` incorrect (clean and injected separately) |
| Successful correction | `c` incorrect and `f` correct |
| Verifier transitions | c→f counts (C→C, I→C, C→I, I→I) per branch type, and decision split: ACCEPT / REVISE with a changed answer / REVISE with the same answer / REJECT |
| False acceptance | Two denominators, both reported: (a) incorrect candidates among ACCEPTs; (b) ACCEPTs among incorrect candidates (miss rate) |
| False rejection | (a) correct candidates among REJECTs; (b) REJECTs among correct candidates. Undefined when there is no REJECT, and reported as undefined |

**Controls:**
- E0 historical identity-replay noise floor (all tasks and dev subset).
- P4 identity-branch noise (dev) against the E0 source.
- Placebo against identity at each location.
- Natural verifier degradation, from E0 and the identity branches.

**Uncertainty:** Wilson 95% intervals for proportions and exact paired counts (better / worse / equal). n is small (≤ 18 sources per cell). The pilot **validates operators**; its effect sizes are not confirmatory.

**Not used:**
- No minimum degradation is required. A valid fault that the downstream agent corrects is still a valid fault.
- A wrong final answer alone is never counted as propagation.

## 7. G4 checks tied to this protocol

- **Determinism:** each operator is run twice with the same inputs, and the outputs must be byte-identical.
- **Validity:** structural validity is 100% for executed branches; semantic validity comes from the validator evidence.
- **Exclusions:** N cells are absent from the executed set.
- **Immutability:** task, reference and source traces have unchanged sha256 before and after; original message hashes are re-verified.
- **Lineage:** every branch traces to its source run and message, the delivered message's parent is the original, and upstream hashes match.
- **Label isolation:** no fault type, severity, seed or validity string occurs in any agent context. A canary search covers the fault ID and type strings.
- **Mock smoke audit** passes.
- **Development-only real pilot** completed, with 0 held-out and 0 main-candidate tasks.

## 8. Implementation details (may be refined in B03; log changes in §9)

- **Number regex:** `(?<![\w.])-?\$?\d{1,3}(?:,\d{3})+(?:\.\d+)?%?|(?<![\w.])-?\$?\d+(?:\.\d+)?%?`. Hyphenated tokens such as `1-hour` match the leading number.
- **Reference annotations:** `<<expr=result>>`, evaluated with a restricted AST evaluator (`+ - * / // % **`, parentheses, numeric literals) in exact fractions. A substituted operand is matched by value.
- **Title matching:** case-insensitive. Also tried: the title without a trailing parenthetical, for example `Foo (band)` → `Foo`, when that is ≥ 4 characters.
- **Base seed:** the E0 experiment seed (20261128).

## 9. Change log

| Date | Change | Reason |
|---|---|---|
| 2026-12-01 | v1 frozen (B02) | — |
| 2026-12-01 | Implementation detail (B03, before any branch ran): an S2 entity swap must use two *distinct* replacement titles that are not themselves targets | A dev dry run mapped two gold titles onto one distractor, which merges two corruptions into one |
