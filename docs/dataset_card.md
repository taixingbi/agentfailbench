# Dataset Card — MultiAgentFailBench task sets (P2)

Status: **pilot = development set; main = CANDIDATE.** The main research manifest is frozen in P6. Nothing here was selected using model outputs.

## Composition

| Dataset | Domain | Source split | Records | Eligible | Pilot | Main candidate | Evaluator |
|---|---|---|---:|---:|---:|---:|---|
| GSM8K | math | test | 1,319 | 1,319 | 20 | 100 | `numeric_exact_match` |
| HumanEval | code | test | 164 | 164 | 20 | 100 | `humaneval_exec` (Docker sandbox) |
| HotpotQA (distractor) | qa | validation | 7,405 | 7,385 | 20 | 100 | `hotpot_answer_em_f1` |
| **Total** | | | | | **60** | **300** | |

- MAST-Data (1,642 traces) is **observational only**. It is never sampled into task sets. See `docs/mast_analysis.md`.
- MARBLE is deferred: an external-validation candidate, not integrated.

## Provenance

Pinned in `configs/datasets/*.yaml` and verified by `multiagentfailbench datasets verify`. Downloaded 2026-11-28T02:24:12Z.

| Dataset | Source (pinned) | Revision | Raw file sha256 | License |
|---|---|---|---|---|
| GSM8K | github.com/openai/grade-school-math `grade_school_math/data/test.jsonl` | git `3101c7d5072418e28b9008a6636bde82a006892c` | `3730d312…c39d14` | MIT |
| HumanEval | github.com/openai/human-eval `data/HumanEval.jsonl.gz` | git `b9453e8f1865df0a0057a1383767caa400acfbcf` | `b796127e…6979ef` | MIT |
| HotpotQA | huggingface.co/datasets/hotpotqa/hotpot_qa `distractor/validation-00000-of-00001.parquet` | HF `1908d6afbbead072334abe2965f91bd2709910ab` | `c20b638c…72f7c6` (= HF LFS oid) | CC BY-SA 4.0 |
| MAST | huggingface.co/datasets/mcemri/MAST-Data (2 JSON files) + GitHub taxonomy files | HF `95118ac9…c41b`; git `a70542e5…8d70` | see `configs/datasets/mast.yaml` | CC-BY-4.0 (HF tag; repo has no LICENSE) |

The official HotpotQA host (`curtis.ml.cmu.edu`) did not respond on 2026-11-28. We used the HotpotQA organization's Hugging Face mirror, pinned by commit. The file's sha256 equals the LFS oid that Hugging Face publishes. (D-013)

## Normalized artifacts (git-ignored; regenerable byte-for-byte)

| Dataset | `tasks.jsonl` sha256 | `references.jsonl` sha256 |
|---|---|---|
| GSM8K | `37f62b9affc2d86b4782c6d6250df553f41ae6fba6fe50512cf36c799a5ca275` | `c5a0b2c0fff42ea6f17781eb3937fabf5682fd063aed98444046b16d3259472a` |
| HumanEval | `e128f108aee6022cf745cd315d6d24780bf2889085335b0123b8e42f2f628e49` | `1785f296dfd679c55e359dee2c5a0b00eee4c9621213522ee4fb2665971bc544` |
| HotpotQA | `040b23f35345531d6029c07ff51c640d33ba0891a81286ef65dffa84870da5a1` | `281be7652fc2f375e2be6edab980c403eed815899d22046e9089f930b0c3d229` |

Materialized splits: `data/pilot/tasks.jsonl` is `c8f5150c…0f9d` and `data/main/tasks.jsonl` is `d28f0f17…ece2`. Manifests (committed): `data/manifests/pilot_manifest.json`, `data/manifests/main_candidate_manifest.json`.

## Task schema and ID rules
- **GSM8K:** `gsm8k_test_<6-digit 0-based line index>`. GSM8K has no native IDs, so `metadata.source_index` records the line.
- **HumanEval:** `humaneval_test_<6-digit n>` from `HumanEval/<n>` (`metadata.source_id`).
- **HotpotQA:** `hotpotqa_validation_<native 24-hex id>` (`metadata.source_id`).
- Reference IDs are `ref_<task_id>`. References live in a separate file and are loaded only by `evaluators/`.

| Field | GSM8K | HumanEval | HotpotQA |
|---|---|---|---|
| Agent-visible `input` | question | prompt (signature + docstring) | question + all supplied paragraphs (frozen rendering) |
| `metadata` | source file / index | source_id, entry_point | source_id, type, level, n_paragraphs, context_chars |
| Hidden reference | final answer (after `####`), rationale, calculator-step count | tests, canonical solution, prompt, entry point, assert count | answer, supporting facts, context titles |

## Sampling (outcome-independent)

Per dataset:
1. Sort the eligible task IDs.
2. Seed `rng = random.Random(derive_seed(42, dataset, "p2-sampling-v1"))` and take `order = rng.sample(ids, 120)`.
3. Pilot = `order[:20]`; main candidate = `order[20:120]`.

Pilot and main are disjoint by construction, and this is verified by tests. Seed 7 gives a different selection (also tested).

## Exclusions (pre-registered, not outcome-based)
- **HotpotQA:** 20 of 7,405 records (0.27%) have a rendered input over 12,000 characters. The cap was fixed in code before the length distribution was examined; its purpose is to fit an 8k-token context with prompts and upstream messages.
- **GSM8K, HumanEval:** none.

## Known limitations
- **Contamination:** GSM8K and HumanEval are probably in the pre-training data of Qwen2.5 and Mistral. Expect high clean accuracy and ceiling effects. Measure in E0.
- **HumanEval size:** pilot + main use 120 of 164 problems (73%). Little headroom for re-sampling.
- **HotpotQA:** the validation split is used as the evaluation split (test labels are not public). Every validation record is labeled `level: hard`. The setting is supplied-context only, with no retrieval.
- **Answer visibility in context:** in 116 of the 120 sampled HotpotQA tasks the answer string occurs in the supplied context. An executor that sees the full context can recover from plan corruption by itself. This is a designed visibility variable, not a defect.
- **Licensing:** HotpotQA is share-alike (D-007). Normalized text is not redistributed; manifests and IDs are.
