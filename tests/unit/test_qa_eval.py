import pytest

from multiagentfailbench.evaluators.qa import (
    exact_match_score,
    f1_score,
    hotpot_answer_em_f1,
    normalize_answer,
)
from multiagentfailbench.schemas import Reference


@pytest.mark.parametrize(
    ("raw", "norm"),
    [
        ("The Eiffel Tower!", "eiffel tower"),
        ("  an   apple ", "apple"),
        ("U.S.A.", "usa"),
        ("A Tale of Two Cities", "tale of two cities"),
        ("yes", "yes"),
    ],
)
def test_normalize_matches_official(raw, norm):
    assert normalize_answer(raw) == norm


def test_em_and_f1_values():
    assert exact_match_score("the Eiffel Tower", "Eiffel Tower")
    f1, p, r = f1_score("Eiffel Tower in Paris", "Eiffel Tower")
    assert (round(p, 4), round(r, 4), round(f1, 4)) == (0.5, 1.0, 0.6667)
    assert f1_score("completely different", "Eiffel Tower") == (0.0, 0.0, 0.0)


def test_yes_no_rule_from_official_script():
    # a yes/no prediction that does not match exactly gets 0 F1 even with token overlap
    assert f1_score("yes", "yes they are")[0] == 0.0
    assert f1_score("no", "yes")[0] == 0.0
    assert f1_score("yes", "yes")[0] == 1.0


def test_evaluator_reports_em_as_success_and_f1_as_detail():
    r = hotpot_answer_em_f1("Paris, France", Reference(reference_id="r", answer="Paris"))
    assert not r.success and r.detail["em"] == 0.0 and 0 < r.detail["f1"] < 1
    assert hotpot_answer_em_f1("paris.", Reference(reference_id="r", answer="Paris")).success
