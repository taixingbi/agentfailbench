"""Dataset adapters for GSM8K, HumanEval and HotpotQA (supplied context).

Agent-visible `Task.input` contains only what a solver legitimately needs. Everything
answer-bearing (final answers, rationales, canonical solutions, tests, supporting facts) goes
into the hidden `Reference`. `Task.metadata` holds only non-answer-bearing provenance.
"""

from __future__ import annotations

import gzip
import json
from collections.abc import Iterator
from pathlib import Path

from multiagentfailbench.datasets.base import NormalizedRecord, check_no_leak
from multiagentfailbench.datasets.sources import RAW_ROOT, DatasetSource
from multiagentfailbench.evaluators.math import parse_numeric_answer
from multiagentfailbench.schemas.task import Reference, Task

# ----------------------------------------------------------------------------- GSM8K


class GSM8KAdapter:
    name = "gsm8k"
    adapter_version = "1.0.0"

    def records(
        self, source: DatasetSource, raw_root: Path = RAW_ROOT
    ) -> Iterator[NormalizedRecord]:
        path = source.file_path("test.jsonl", raw_root)
        with open(path, encoding="utf-8") as f:
            for idx, line in enumerate(f):
                raw = json.loads(line)
                question, solution = raw["question"], raw["answer"]
                if "####" not in solution:
                    raise ValueError(f"gsm8k line {idx}: no '####' final answer")
                final = solution.rsplit("####", 1)[1].strip()
                parsed = parse_numeric_answer(final)
                if parsed.status != "ok":
                    raise ValueError(f"gsm8k line {idx}: unparseable reference {final!r}")
                tid = f"gsm8k_test_{idx:06d}"
                task = Task(
                    task_id=tid,
                    dataset="gsm8k",
                    dataset_revision=source.revision.value,
                    domain="math",
                    split="test",
                    input=question,
                    metadata={
                        "source_file": "test.jsonl",
                        "source_index": idx,
                        "adapter_version": self.adapter_version,
                    },
                    evaluator_type="numeric_exact_match",
                    reference_id=f"ref_{tid}",
                )
                ref = Reference(
                    reference_id=f"ref_{tid}",
                    answer=final,
                    extra={"rationale": solution, "n_calculator_annotations": solution.count("<<")},
                )
                check_no_leak(task, ref, ["rationale"])
                yield NormalizedRecord(task, ref, eligible=True)


# ----------------------------------------------------------------------------- HumanEval


class HumanEvalAdapter:
    name = "humaneval"
    adapter_version = "1.0.0"

    def records(
        self, source: DatasetSource, raw_root: Path = RAW_ROOT
    ) -> Iterator[NormalizedRecord]:
        path = source.file_path("HumanEval.jsonl.gz", raw_root)
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                raw = json.loads(line)
                orig = raw["task_id"]  # "HumanEval/<n>"
                n = int(orig.split("/")[1])
                tid = f"humaneval_test_{n:06d}"
                task = Task(
                    task_id=tid,
                    dataset="humaneval",
                    dataset_revision=source.revision.value,
                    domain="code",
                    split="test",
                    input=raw["prompt"],
                    metadata={
                        "source_id": orig,
                        "entry_point": raw["entry_point"],
                        "adapter_version": self.adapter_version,
                    },
                    evaluator_type="humaneval_exec",
                    reference_id=f"ref_{tid}",
                )
                ref = Reference(
                    reference_id=f"ref_{tid}",
                    tests=raw["test"],
                    extra={
                        "prompt": raw["prompt"],
                        "entry_point": raw["entry_point"],
                        "canonical_solution": raw["canonical_solution"],
                        "n_test_asserts": raw["test"].count("assert"),
                    },
                )
                check_no_leak(task, ref, ["tests", "canonical_solution"])
                yield NormalizedRecord(task, ref, eligible=True)


# ----------------------------------------------------------------------------- HotpotQA

# Frozen supplied-context protocol (D-012). Changing anything here requires a new
# adapter_version, and therefore new normalized checksums and manifests.
HOTPOT_MAX_INPUT_CHARS = 12_000


def render_hotpot_input(question: str, titles: list[str], sentences: list[list[str]]) -> str:
    """All supplied paragraphs, in original order, no supporting-fact markers, no truncation."""
    blocks = []
    for i, (title, sents) in enumerate(zip(titles, sentences, strict=True), 1):
        body = "".join(sents).strip()
        blocks.append(f"[{i}] {title}\n{body}")
    return f"Question: {question}\n\nContext:\n" + "\n\n".join(blocks)


class HotpotQAAdapter:
    name = "hotpotqa"
    adapter_version = "1.0.0"

    def records(
        self, source: DatasetSource, raw_root: Path = RAW_ROOT
    ) -> Iterator[NormalizedRecord]:
        import pyarrow.parquet as pq

        table = pq.read_table(source.file_path("validation-00000-of-00001.parquet", raw_root))
        for row in table.to_pylist():
            orig = row["id"]
            tid = f"hotpotqa_validation_{orig.lower()}"
            ctx = row["context"]
            text = render_hotpot_input(row["question"], ctx["title"], ctx["sentences"])
            sf = row["supporting_facts"]
            task = Task(
                task_id=tid,
                dataset="hotpotqa",
                dataset_revision=source.revision.value,
                domain="qa",
                split="validation",
                input=text,
                metadata={
                    "source_id": orig,
                    "type": row["type"],
                    "level": row["level"],
                    "n_paragraphs": len(ctx["title"]),
                    "context_chars": len(text),
                    "adapter_version": self.adapter_version,
                },
                evaluator_type="hotpot_answer_em_f1",
                reference_id=f"ref_{tid}",
            )
            ref = Reference(
                reference_id=f"ref_{tid}",
                answer=row["answer"],
                supporting_facts=tuple(zip(sf["title"], sf["sent_id"], strict=True)),
                extra={"context_titles": list(ctx["title"])},
            )
            eligible = len(text) <= HOTPOT_MAX_INPUT_CHARS
            yield NormalizedRecord(
                task,
                ref,
                eligible=eligible,
                exclusion_reason="" if eligible else f"input_chars>{HOTPOT_MAX_INPUT_CHARS}",
            )


ADAPTERS = {a.name: a for a in (GSM8KAdapter(), HumanEvalAdapter(), HotpotQAAdapter())}
