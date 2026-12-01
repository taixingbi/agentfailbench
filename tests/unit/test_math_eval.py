from fractions import Fraction

import pytest

from multiagentfailbench.evaluators.math import numeric_exact_match, parse_numeric_answer
from multiagentfailbench.schemas import Reference


def ref(ans: str) -> Reference:
    return Reference(reference_id="r", answer=ans)


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("18", 18),
        ("-7", -7),
        ("−7", -7),  # unicode minus
        ("3.5", Fraction(7, 2)),
        ("1,234", 1234),
        ("$1,234.50", Fraction(246900, 200)),
        ("3/4", Fraction(3, 4)),
        ("6/8", Fraction(3, 4)),
        ("18.00", 18),
        ("50%", 50),
        ("18 dollars", 18),
        ("The answer is 42.", 42),
        ("#### 72", 72),
        ("Final answer: 5", 5),
        ("I computed 3 + 4 = 7. Final answer: 7", 7),  # marker selects the last segment
        ("18 (18 dollars)", 18),  # same value repeated
        ("+12", 12),
        (".5", Fraction(1, 2)),
    ],
)
def test_parse_ok(text, value):
    p = parse_numeric_answer(text)
    assert p.status == "ok", (text, p)
    assert p.value == value


@pytest.mark.parametrize(
    ("text", "status"),
    [
        ("", "empty"),
        ("   ", "empty"),
        (None, "empty"),
        ("eighteen", "no_number"),
        ("I am not sure", "no_number"),
        ("3 + 4 = 7", "ambiguous"),  # no marker, several values: never guess
        ("either 5 or 6", "ambiguous"),
        ("5,6", "ambiguous"),
        ("1,23", "ambiguous"),  # malformed grouping
        ("5-3", "ambiguous"),
        ("1e3", "unsupported"),
        ("1 1/2", "unsupported"),
        ("3/0", "unsupported"),
        ("1/2/3", "no_number"),
        ("x2 y3", "no_number"),  # digits glued to identifiers are not numbers
    ],
)
def test_parse_failures(text, status):
    assert parse_numeric_answer(text).status == status


def test_evaluator_distinguishes_incorrect_from_parse_failure():
    ok = numeric_exact_match("Final answer: 1,000", ref("1000"))
    assert ok.success and ok.detail["status"] == "correct"
    wrong = numeric_exact_match("999", ref("1000"))
    assert not wrong.success and wrong.detail["status"] == "incorrect"
    pf = numeric_exact_match("not sure, maybe 999 or 1000", ref("1000"))
    assert not pf.success and pf.detail["status"] == "parse_failure"
    assert pf.detail["reason"] == "ambiguous"


def test_equivalent_forms_match_exactly():
    assert numeric_exact_match("0.75", ref("3/4")).success
    assert numeric_exact_match("18.0", ref("18")).success
    assert not numeric_exact_match("0.333", ref("1/3")).success  # no float tolerance


def test_unparseable_reference_is_a_data_error():
    with pytest.raises(ValueError):
        numeric_exact_match("5", ref("five"))
