"""Reference-free answer keys: the evaluator's own normalization, without any Reference.

Used by the orchestrator to vote between samples (B1 self-consistency, D-020). A key never
depends on hidden data, so injecting it into agent-side orchestration leaks nothing. `None`
means "this answer cannot be compared" and casts no vote.
"""

from __future__ import annotations

from collections.abc import Callable

from multiagentfailbench.evaluators.code import extract_code
from multiagentfailbench.evaluators.math import format_fraction, parse_numeric_answer
from multiagentfailbench.evaluators.qa import normalize_answer
from multiagentfailbench.evaluators.registry import _normalize_text

AnswerKey = Callable[[str], str | None]


def numeric_key(answer: str) -> str | None:
    p = parse_numeric_answer(answer)
    return format_fraction(p.value) if p.status == "ok" and p.value is not None else None


def hotpot_key(answer: str) -> str | None:
    return normalize_answer(answer) or None


def code_key(answer: str) -> str | None:
    # Textual identity after whitespace normalization. Semantically equivalent programs with
    # different text get different keys, so for code the vote is weak (documented limitation).
    lines = [ln.rstrip() for ln in extract_code(answer).splitlines()]
    text = "\n".join(ln for ln in lines if ln.strip())
    return text or None


def text_key(answer: str) -> str | None:
    return _normalize_text(answer) or None


ANSWER_KEYS: dict[str, AnswerKey] = {
    "numeric_exact_match": numeric_key,
    "hotpot_answer_em_f1": hotpot_key,
    "humaneval_exec": code_key,
    "exact_match": text_key,
}


def answer_key_for(evaluator_type: str) -> AnswerKey:
    if evaluator_type not in ANSWER_KEYS:
        raise ValueError(f"no answer key registered for {evaluator_type!r}")
    return ANSWER_KEYS[evaluator_type]
