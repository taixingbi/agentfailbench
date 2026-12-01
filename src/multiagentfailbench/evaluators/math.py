"""Deterministic numeric answer evaluation (GSM8K).

Protocol (see docs/evaluator_protocol.md):
1. Input is the workflow's final *answer field* only, never reasoning text.
2. If an explicit marker exists ("####", "final answer:", "answer is"), only the text after the
   LAST marker is considered.
3. In that segment, all numeric tokens are extracted: integers, decimals, comma-grouped
   thousands, simple fractions a/b, with an optional sign. Currency symbols and % are ignored.
4. Exactly one distinct numeric VALUE is required. 0 → parse_failure(no_number);
   >1 distinct → parse_failure(ambiguous). Repeating the same value ("18 (18 dollars)") is fine.
5. Values are compared exactly as Fractions (18 == 18.00 == 36/2).
Unsupported forms (scientific notation, number words, mixed numbers) are parse failures, never
silently converted.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import Literal

from multiagentfailbench.schemas.result import EvaluationResult
from multiagentfailbench.schemas.task import Reference

EVALUATOR_VERSION = "1.0.0"

_MARKER = re.compile(r"(?:####|final\s+answer\s*(?:is|:)?|\banswer\s*(?:is|:))", re.I)
_NUM = r"(?:\d{1,3}(?:,\d{3})+(?!\d)|\d+)(?:\.\d+)?|\.\d+"
_TOKEN = re.compile(
    rf"(?<![A-Za-z0-9./])(?P<sign>[-+]?)(?P<a>{_NUM})(?:\s*/\s*(?P<b>{_NUM}))?(?![0-9/])"
)
_SCI = re.compile(r"\d[eE][-+]?\d")
_MIXED = re.compile(r"\d\s+\d+\s*/\s*\d")
_UNICODE_MINUS = str.maketrans({"−": "-", "–": "-", "—": "-", " ": " "})

ParseStatus = Literal["ok", "no_number", "ambiguous", "unsupported", "empty"]


@dataclass(frozen=True)
class NumericParse:
    status: ParseStatus
    value: Fraction | None
    candidates: tuple[str, ...] = ()
    segment: str = ""


def _to_fraction(s: str) -> Fraction:
    try:
        return Fraction(Decimal(s.replace(",", "")))
    except InvalidOperation as e:
        raise ValueError(s) from e


def parse_numeric_answer(text: str | None) -> NumericParse:
    if text is None or not text.strip():
        return NumericParse("empty", None)
    t = text.translate(_UNICODE_MINUS)
    markers = list(_MARKER.finditer(t))
    segment = t[markers[-1].end() :] if markers else t
    segment = segment.strip()
    if _SCI.search(segment) or _MIXED.search(segment):
        return NumericParse("unsupported", None, segment=segment)
    values: list[Fraction] = []
    raw: list[str] = []
    for m in _TOKEN.finditer(segment):
        num = _to_fraction(m.group("a"))
        if m.group("b") is not None:
            den = _to_fraction(m.group("b"))
            if den == 0:
                return NumericParse("unsupported", None, (m.group(0),), segment)
            num = num / den
        if m.group("sign") == "-":
            num = -num
        values.append(num)
        raw.append(m.group(0).strip())
    distinct = set(values)
    if not distinct:
        return NumericParse("no_number", None, segment=segment)
    if len(distinct) > 1:
        return NumericParse("ambiguous", None, tuple(raw), segment)
    return NumericParse("ok", values[0], tuple(raw), segment)


def format_fraction(v: Fraction) -> str:
    return str(v.numerator) if v.denominator == 1 else f"{v.numerator}/{v.denominator}"


def numeric_exact_match(answer: str, ref: Reference) -> EvaluationResult:
    gold = parse_numeric_answer(ref.answer)
    if gold.status != "ok":  # a reference that cannot be parsed is a data bug, not a miss
        raise ValueError(f"reference {ref.reference_id} is not a single number: {ref.answer!r}")
    pred = parse_numeric_answer(answer)
    if pred.status != "ok":
        return EvaluationResult(
            evaluator="numeric_exact_match",
            evaluator_version=EVALUATOR_VERSION,
            success=False,
            detail={
                "status": "parse_failure",
                "reason": pred.status,
                "candidates": list(pred.candidates),
            },
        )
    ok = pred.value == gold.value
    return EvaluationResult(
        evaluator="numeric_exact_match",
        evaluator_version=EVALUATOR_VERSION,
        success=ok,
        detail={"status": "correct" if ok else "incorrect", "parsed": format_fraction(pred.value)},  # type: ignore[arg-type]
    )
