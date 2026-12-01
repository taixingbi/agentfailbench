# Evaluator Protocol (v1.0.0, P2)

All evaluators share these rules:
- They are independent of the workflow and run only after termination, on the workflow's `final_answer` field.
- They read hidden `Reference`s through `ReferenceStore`. Only `multiagentfailbench.evaluators` may do that, and the AST test `tests/research/test_isolation.py` enforces it.
- A missing final answer is a failure with `status = no_final_answer`.
- Infrastructure problems are raised, never scored. An unparseable reference raises `ValueError`, and an unavailable sandbox raises `SandboxUnavailable`.

Each evaluator's `EvaluationResult.detail.status` separates *incorrect* from *unparseable* outcomes.

## GSM8K — `numeric_exact_match` (`evaluators/math.py`)

| Step | Rule |
|---|---|
| Input | The final answer field only. Reasoning text is never searched for a fallback number. |
| Marker | If `####`, `final answer[:/is]` or `answer is/:` occurs, use only the text after the **last** marker. |
| Tokens | Integers, decimals, comma-grouped thousands (`1,234`), simple fractions `a/b`, optional sign. Unicode minus and dashes become `-`. Currency symbols and `%` are ignored. Digits glued to letters (`x2`) are not numbers. |
| Decision | Exactly **one distinct value** is required. 0 values → `parse_failure:no_number`. >1 distinct values → `parse_failure:ambiguous`. A repeated identical value is fine. |
| Unsupported | Scientific notation, mixed numbers (`1 1/2`), zero denominators → `parse_failure:unsupported`. Number words → `no_number`. |
| Compare | Exact `Fraction` equality, with no tolerance: `0.75 == 3/4 == 6/8`, `18 == 18.00`, but `0.333 != 1/3`. |
| Output | `status ∈ {correct, incorrect, parse_failure}` plus the parsed value or the failure reason. |

**Validation:**
- 36 parser and evaluator fixture tests (positive, negative and adversarial) in `tests/unit/test_math_eval.py`.
- All 1,319 GSM8K reference answers parse to a single value, and each self-evaluates as `correct` (`tests/research/test_dataset_pipeline.py`).

**Known limitation:** an answer such as "about 18" passes. Hedge words are not penalized.

## HotpotQA — `hotpot_answer_em_f1` (`evaluators/qa.py`)

- `normalize_answer`, `f1_score` and `exact_match_score` are **ported verbatim** from `hotpot_evaluate_v1.py` at hotpotqa/hotpot@`3635853403a8735609ee997664e1528f4480762a`. That includes the rule that a yes/no/noanswer prediction which does not exactly match gets F1 = 0.
- `success` = answer **EM** (the primary binary outcome, used for TSR). `detail` reports `em`, `f1`, `precision` and `recall`. F1 is a secondary metric (D-019).
- Supporting-fact metrics are not computed: agents do not predict supporting facts. Supporting facts stay hidden in the Reference for future fault targeting.

**Validation:**
- Official-behavior fixtures in `tests/unit/test_qa_eval.py`.
- 2,000 HotpotQA references self-evaluate with EM = 1 (`tests/research/test_dataset_pipeline.py`).

**Supplied-context protocol (frozen, D-012, adapter v1.0.0):**
- All supplied paragraphs in original dataset order.
- Each paragraph is rendered as `[k] <title>\n<sentences concatenated>`, after `Question: …\n\nContext:\n`.
- No supporting-fact markers. No truncation.
- Records whose rendered input exceeds 12,000 characters are excluded before sampling (20 of 7,405).
- No retrieval, live or otherwise.

## HumanEval — `humaneval_exec` (`evaluators/code.py`, `evaluators/sandbox.py`)

**Program assembly** follows the official `check_program`:

```text
prompt + completion + "\n\n" + test + "\n\ncheck(" + entry_point + ")\n"
```

- **Documented addition:** if the answer contains a fenced code block, the first fenced block is used.
- A full function definition works as well as a body, because a later `def` overrides the docstring-only stub.
- Execution happens only in the Docker sandbox (`docs/sandbox_security.md`).

**Sandbox statuses:**
- `passed`: no exception.
- `failed`: AssertionError.
- `syntax_error`.
- `runtime_error`: any other exception, including `SystemExit`. Exiting early does not count as passing.
- `timeout`: 15 s wall clock, including container start.
- `memory_limit`.
- `no_result`.
- `success` is true only for `passed`.

**Validation:**
- `multiagentfailbench evaluators validate-humaneval` wrote its report to `results/tables/humaneval_reference_validation.json`.
- **Positive control:** canonical solutions pass for **164/164** tasks.
- **Negative control:** a `pass` stub passes **0/164** (159 `failed`, 5 `runtime_error`).
- 14 sandbox and evaluator tests in `tests/integration/test_sandbox.py`.

**Known limitations:**
- pass@1 depends on the coverage of the hidden tests.
- The 15 s timeout includes container start, which takes about 0.15 to 0.2 s on this host. Solutions that are correct but very slow can time out.
