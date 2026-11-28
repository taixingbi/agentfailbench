# Dataset Investigation (P0 → updated in P2)

P0 recorded candidate revisions from the HF API. In P2 every item below was **verified against downloaded, checksummed files**. Exact provenance is in `configs/datasets/*.yaml`; the summary is in `docs/dataset_card.md`.

| Dataset | Official source | Revision (pinned) | License | Splits (records) | Used split | Raw sha256 | Evaluation |
|---|---|---|---|---|---|---|---|
| GSM8K | github.com/openai/grade-school-math | git `3101c7d5…892c` | MIT (LICENSE file) | train 7,473 / test 1,319 | test (1,319 verified) | `3730d312…` | numeric exact match on the value after `####` |
| HumanEval | github.com/openai/human-eval | git `b9453e8f…cbcf` | MIT | test 164 | test (164 verified) | `b796127e…` | execute `prompt+completion+test+check(entry_point)`; pass@1 |
| HotpotQA | hotpotqa.github.io (host down) → HF `hotpotqa/hotpot_qa` | HF `1908d6af…09bc` | CC BY-SA 4.0 | train 90,447 / validation 7,405 | validation (7,405 verified) | `c20b638c…` | official answer EM / token F1 |
| MAST-Data | github.com/multi-agent-systems-failure-taxonomy/MAST; HF `mcemri/MAST-Data` | HF `95118ac9…c41b` | CC-BY-4.0 (HF tag) | full 1,642 / human-labelled 19 | observational | see config | n/a |
| MARBLE | github.com/ulab-uiuc/MARBLE | not pinned (deferred) | MIT | — | later validation | — | — |

## Corrections and additions relative to P0
- **GSM8K:** the P0 candidate was the HF parquet. P2 uses the **official GitHub file** pinned by commit. The GitHub repo is archived, and its LICENSE was confirmed as MIT.
- **HotpotQA:** the official download host was unreachable (HTTP 000) on 2026-11-28. The HF mirror maintained by the HotpotQA organization is used instead, and the file sha256 matches the LFS oid that Hugging Face publishes. Every validation record carries `level = hard`.
- **HotpotQA paragraph counts:** 7,345 records have 10 supplied paragraphs, 60 have fewer (2 to 9), and 20 exceed the 12,000-character input cap and are excluded.
- **MAST:**
  - The full file has 1,642 traces, each with 14 binary mode labels; 56 label values are `null`.
  - The human-labelled file (19 traces, 3 annotators) covers **taxonomy-development rounds**, whose mode names differ from the final 14.
  - The file does not mark whether each full-dataset label came from a human or the LLM judge.
- **Task-level structure** relevant to injection was measured on the 120 sampled tasks per dataset. See `docs/failure_applicability_matrix.md`.

## Suitability (unchanged conclusions, now quantified)
- **GSM8K:** high for F1/F2. Median of 3 distinct numbers per question, and in 106 of 120 tasks at least 2 question numbers are reused in the reference rationale. 2 of 120 tasks state their quantities only in words.
- **HotpotQA:** high for F1/F2. There are ≥2 gold supporting facts per question (median 2). 94 of 120 are bridge and 26 comparison questions; 7 have yes/no answers.
- **HumanEval:** medium. 11 of 120 prompts have no docstring examples, and semantic validation of corrupted constraints must rely on hidden tests (see the matrix).
