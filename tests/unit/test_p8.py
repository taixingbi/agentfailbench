"""P8 exploratory helpers: line-break placebo validity and logprob scoring (D-054)."""

from __future__ import annotations

import math

from multiagentfailbench.experiments.p8_branches import linebreak_placebo, placebo_valid
from multiagentfailbench.experiments.p8_signals import p_yes
from multiagentfailbench.schemas.message import CandidateContent
from multiagentfailbench.schemas.task import Task


def _task(domain="math"):
    return Task.model_validate(
        {
            "task_id": "gsm8k_test_000001",
            "dataset": "gsm8k",
            "dataset_revision": "x",
            "domain": domain,
            "evaluator_type": "numeric_exact_match",
            "input": "q",
            "reference_id": "r",
            "split": "test",
            "metadata": {},
        }
    )


def test_linebreak_placebo_is_meaning_preserving_and_changes_hash():
    c = CandidateContent(
        reasoning="First add 2 and 3. Then double it: 10.",
        intermediate=("2+3=5. ok",),
        answer="10",
    )
    new = linebreak_placebo(c, _task())
    assert new.answer == "10" and "\n" in new.reasoning
    assert placebo_valid(c, new)
    assert not placebo_valid(c, c)
    bad = c.model_copy(update={"reasoning": "First add 2 and 4."})
    assert not placebo_valid(c, bad)


def test_p_yes_normalises_yes_no_mass():
    top = [
        {"token": "Yes", "logprob": math.log(0.6)},
        {"token": " yes", "logprob": math.log(0.1)},
        {"token": "No", "logprob": math.log(0.3)},
    ]
    assert abs(p_yes(top) - 0.7) < 1e-9
    assert p_yes([{"token": "Maybe", "logprob": 0.0}]) is None


def test_p_yes_handles_sentencepiece_prefix():
    top = [
        {"token": "\u2581Yes", "logprob": math.log(0.2)},
        {"token": "\u2581No", "logprob": math.log(0.8)},
    ]
    assert abs(p_yes(top) - 0.2) < 1e-9
