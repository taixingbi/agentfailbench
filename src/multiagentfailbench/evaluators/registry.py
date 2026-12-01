"""Evaluator registry. Dispatch is by `Task.evaluator_type`."""

from __future__ import annotations

import unicodedata
from collections.abc import Callable

from multiagentfailbench.evaluators.code import HumanEvalExecution
from multiagentfailbench.evaluators.math import numeric_exact_match
from multiagentfailbench.evaluators.qa import hotpot_answer_em_f1
from multiagentfailbench.evaluators.reference_store import ReferenceStore
from multiagentfailbench.schemas.result import EvaluationResult
from multiagentfailbench.schemas.task import Reference, Task

EvaluatorFn = Callable[[str, Reference], EvaluationResult]


def _normalize_text(s: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", s).strip().lower().split())


def exact_match(answer: str, ref: Reference) -> EvaluationResult:
    if ref.answer is None:
        raise ValueError(f"reference {ref.reference_id} has no answer for exact_match")
    ok = _normalize_text(answer) == _normalize_text(ref.answer)
    return EvaluationResult(evaluator="exact_match", evaluator_version="0.1.0", success=ok)


EVALUATORS: dict[str, EvaluatorFn] = {
    "exact_match": exact_match,
    "numeric_exact_match": numeric_exact_match,
    "hotpot_answer_em_f1": hotpot_answer_em_f1,
    "humaneval_exec": HumanEvalExecution(),
}


def evaluate(task: Task, final_answer: str | None, store: ReferenceStore) -> EvaluationResult:
    if task.evaluator_type not in EVALUATORS:
        raise ValueError(f"no evaluator registered for {task.evaluator_type!r}")
    if final_answer is None:
        return EvaluationResult(
            evaluator=task.evaluator_type,
            evaluator_version="n/a",
            success=False,
            detail={"status": "no_final_answer"},
        )
    return EVALUATORS[task.evaluator_type](final_answer, store.get(task.reference_id))
