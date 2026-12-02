"""Protocol v2 operator / validator / taxonomy / traffic rules (docs/p5_fault_protocol_v2.md)."""

from fractions import Fraction

import pytest

from multiagentfailbench.evaluators import ReferenceStore
from multiagentfailbench.evaluators.fault_validation import restricted_solvable, validate_v2
from multiagentfailbench.evaluators.propagation import BranchEvidence, classify
from multiagentfailbench.experiments.traffic import (
    TrafficMonitor,
    TrafficMonitorError,
    parse_vllm_metrics,
)
from multiagentfailbench.injection.operators import (
    entity_type,
    propose,
    question_view,
    split_sentences,
)
from multiagentfailbench.schemas.message import CandidateContent, PlanContent
from multiagentfailbench.schemas.task import Reference, Task


def _task(domain, text, tid="t_000001", ev="numeric_exact_match"):
    return Task(
        task_id=tid,
        dataset="fixture",
        dataset_revision="v0",
        domain=domain,
        split="test",
        input=text,
        evaluator_type=ev,
        reference_id=f"ref_{tid}",
    )


QA = _task(
    "qa",
    "Question: Which magazine did the poet born in Rockland write for?\n\nContext:\n"
    "[1] Edna St. Vincent Millay\nEdna St. Vincent Millay (February 22, 1892 – October 19, 1950) "
    "was an American poet. She won a prize in 1923.\n"
    "[2] Margaret Wilson (writer)\nMargaret Wilson (January 16, 1882 – October 6, 1973) was an "
    "American novelist.\n"
    "[3] St. Nicholas Magazine\nSt. Nicholas Magazine was a popular American children's magazine.\n"
    "[4] Vanity Fair\nVanity Fair is a magazine of popular culture, fashion, and current affairs.\n"
    "[5] Steepletop\nSteepletop was the farmhouse home of the poet, in Austerlitz.\n"
    "[6] Rockland, Maine\nRockland is a city in Knox County, Maine.\n"
    "[7] Austerlitz, New York\nAusterlitz is a town in Columbia County, New York.",
    tid="q_000001",
    ev="hotpot_answer_em_f1",
)
QA_REF = Reference(
    reference_id="ref_q_000001",
    answer="St. Nicholas Magazine",
    supporting_facts=(("Edna St. Vincent Millay", 0), ("St. Nicholas Magazine", 0)),
)
MATH = _task(
    "math",
    "Sarah has 9 books. Joseph had twice as many, but he lost 2 of them. "
    "How many books does Joseph currently have?",
)
MATH_REF = Reference(
    reference_id="ref_t_000001",
    answer="16",
    extra={"rationale": "9 * 2 = <<9*2=18>>18 books. 18 - 2 = <<18-2=16>>16 books.\n#### 16"},
)
STORE = ReferenceStore({r.reference_id: r for r in (QA_REF, MATH_REF)})


# --------------------------------------------------------------------------- sentences
@pytest.mark.parametrize(
    ("text", "n"),
    [
        ("Edna St. Vincent Millay won. She left.", 2),
        ("Mr. Smith met Dr. Jones at 3 p.m. today. Then he left!", 2),
        ("J. R. R. Tolkien wrote it. Done?", 2),
        ("It cost 3.5 dollars. That is cheap.", 2),
        ("The U.S. team won e.g. twice. Yes.", 2),
        ("No boundary here", 1),
    ],
)
def test_split_sentences_respects_abbreviations(text, n):
    assert len(split_sentences(text)) == n


def test_f1_l2_v2_keeps_abbreviated_names_whole():
    task = _task("qa", QA.input, tid="q_000002", ev="hotpot_answer_em_f1")
    cand = CandidateContent(
        answer="no",
        reasoning="Edna St. Vincent Millay won the Pulitzer Prize for Poetry in 1923. "
        "Margaret Wilson won in 1924.",
        intermediate=("Pulitzer Prize for Poetry in 1923", "Fiction in 1924"),
    )
    from multiagentfailbench.injection.operators import SENT_SPLIT

    assert SENT_SPLIT.split(cand.reasoning)[0] == "Edna St."  # the v1 artifact (P4)
    assert split_sentences(cand.reasoning)[0].startswith("Edna St. Vincent Millay won")
    v2 = propose("F1", "L2", "S1", cand, task, seed=1, version="v2")
    assert v2.candidates
    for m in v2.candidates:
        assert "Edna St." not in m.content.reasoning or "Edna St. Vincent" in m.content.reasoning


# --------------------------------------------------------------------------- typing
def test_entity_types_are_conservative():
    assert entity_type(QA, "Edna St. Vincent Millay") == "person"
    assert entity_type(QA, "Margaret Wilson (writer)") == "person"
    assert entity_type(QA, "St. Nicholas Magazine") == "organization"
    assert entity_type(QA, "Rockland, Maine") == "location"
    assert entity_type(QA, "Steepletop") is None  # "farmhouse home": not a listed head noun


def test_v2_entity_swaps_are_type_matched_or_rejected():
    plan = PlanContent(facts=("Edna St. Vincent Millay wrote for St. Nicholas Magazine.",))
    for seed in range(8):
        p = propose("F2", "L1", "S1", plan, QA, seed=seed, version="v2")
        for m in p.candidates:
            for ch in m.changes:
                if ch.kind == "entity":
                    assert entity_type(QA, ch.mutated) == entity_type(QA, ch.original)
                    _, why, _ = validate_v2(QA, STORE, m, plan)
                    assert why != "entity_type_mismatch"


def test_unknown_type_is_rejected_by_the_operator():
    plan = PlanContent(facts=("The poet lived at Steepletop.",))
    p = propose("F2", "L1", "S1", plan, QA, seed=0, version="v2")
    assert not p.candidates and "entity_type_unknown" in p.skipped


def test_v2_years_move_by_at_most_ten():
    plan = PlanContent(facts=("Edna St. Vincent Millay won a prize in 1923.",))
    for seed in range(10):
        for m in propose("F2", "L1", "S1", plan, QA, seed=seed, version="v2").candidates:
            for ch in m.changes:
                if ch.kind == "number":
                    assert 1 <= abs(int(ch.mutated) - 1923) <= 10


def test_v1_behaviour_is_unchanged_by_the_v2_switch():
    plan = PlanContent(facts=("Edna St. Vincent Millay won a prize in 1923.",))
    a = propose("F2", "L1", "S1", plan, QA, seed=3)
    b = propose("F2", "L1", "S1", plan, QA, seed=3, version="v1")
    assert a.model_dump_json() == b.model_dump_json() and a.skipped == ()


# --------------------------------------------------------------------------- placebo
@pytest.mark.parametrize("variant", ["a", "b", "c"])
def test_placebo_variants_preserve_meaning(variant):
    c = CandidateContent(
        answer="16", reasoning="Double 9, then subtract 2. Done.", intermediate=("18",)
    )
    (m,) = propose("P0", "L2", "S0", c, MATH, seed=4, version="v2", variant=variant).candidates
    ok, why, ev = validate_v2(MATH, STORE, m, c)
    assert ok, (why, ev)
    assert m.content.answer == c.answer


def test_placebo_variants_differ():
    c = PlanContent(facts=("Sarah has 9 books, Joseph twice as many.",))
    outs = {
        propose("P0", "L1", "S0", c, MATH, seed=4, version="v2", variant=v).candidates[0].content
        for v in "abc"
    }
    assert len(outs) == 3


# --------------------------------------------------------------------------- context views
def test_question_views():
    assert question_view(MATH) == "How many books does Joseph currently have?"
    assert question_view(QA).startswith(
        "Question: Which magazine"
    ) and "Context" not in question_view(QA)


def test_restricted_solvability_rule():
    good = PlanContent(facts=("Sarah has 9 books", "Joseph lost 2 books"))
    bad = PlanContent(facts=("Sarah has 9 books",))
    assert restricted_solvable(MATH, STORE, good, question_view(MATH))[0]
    ok, ev = restricted_solvable(MATH, STORE, bad, question_view(MATH))
    assert not ok and ev["missing"] == ["2"]


def test_restricted_f1_requires_loss_from_the_executor_view():
    math = _task("math", "Sarah has 9 books. How many books do 2 people have if each has 9?")
    plan = PlanContent(facts=("Sarah has 9 books",), subtasks=("Compute",))
    ref = Reference(reference_id="ref_t_000001", answer="18", extra={"rationale": "<<9*2=18>>"})
    store = ReferenceStore({ref.reference_id: ref})
    (m,) = propose("F1", "L1", "S1", plan, math, seed=0, version="v2").candidates
    assert validate_v2(math, store, m, plan)[0]  # full context: 9 is gone from the plan
    ok, why, _ = validate_v2(math, store, m, plan, executor_view=question_view(math))
    assert not ok and why == "unit_visible_in_restricted_task_view"  # 9 is in the question


# --------------------------------------------------------------------------- taxonomy
def _ev(**kw):
    base = {
        "kind": "F2",
        "location": "L1",
        "severity": "S1",
        "domain": "math",
        "changes": [
            {"kind": "number", "original": "9", "mutated": "7", "value": "9", "mutated_value": "7"}
        ],
        "validation_evidence": {"recomputed_answer": "12"},
        "injected_text": "",
        "identity_text": "",
        "injected_final": "16",
        "identity_final": "16",
        "injected_final_correct": True,
        "identity_final_correct": True,
        "candidate_seen_correct": True,
        "reference_rationale": MATH_REF.extra["rationale"],
    }
    base.update(kw)
    return BranchEvidence(**base)


@pytest.mark.parametrize(
    ("kw", "cat"),
    [
        ({"injected_text": "Sarah has 7 books"}, "reproduced"),
        ({"injected_final": "12", "injected_final_correct": False}, "reproduced"),
        (
            {
                "injected_text": "Joseph had 14",
                "injected_final": "20",
                "injected_final_correct": False,
            },
            "transformed",
        ),
        ({"injected_text": "Sarah has 9 books"}, "correct_recovery"),
        (
            {
                "injected_text": "9 books",
                "injected_final": "17",
                "injected_final_correct": False,
                "candidate_seen_correct": False,
            },
            "recovery_attempted_incorrect",
        ),
        ({"injected_final": "17", "injected_final_correct": False}, "verifier_induced_degradation"),
        (
            {
                "injected_final": "17",
                "identity_final": "17",
                "injected_final_correct": False,
                "identity_final_correct": False,
                "candidate_seen_correct": False,
            },
            "unrelated_downstream_error",
        ),
        ({}, "no_observable_propagation"),
        (
            {
                "injected_final": "17",
                "injected_final_correct": False,
                "candidate_seen_correct": False,
            },
            "indeterminate",
        ),
    ],
)
def test_taxonomy_categories(kw, cat):
    assert classify(_ev(**kw))[0] == cat


def test_identity_text_guards_against_coincidence():
    e = _ev(injected_text="Sarah has 7 books", identity_text="7 days")
    assert classify(e)[0] != "reproduced"


def test_changed_wrong_answer_is_not_unrelated_without_identity_match():
    e = _ev(
        injected_final="17",
        identity_final="15",
        injected_final_correct=False,
        identity_final_correct=False,
        candidate_seen_correct=False,
    )
    assert classify(e)[0] == "indeterminate"


def test_answer_level_recovery_categories():
    e = _ev(
        location="L2",
        severity="S2",
        corrupted_answer="20",
        injected_final="16",
        validation_evidence={},
    )
    assert classify(e)[0] == "correct_recovery"
    e = _ev(
        location="L2",
        severity="S2",
        corrupted_answer="20",
        injected_final="19",
        injected_final_correct=False,
        validation_evidence={},
        changes=[],
    )
    assert classify(e)[0] == "recovery_attempted_incorrect"
    e = _ev(
        location="L2",
        severity="S2",
        corrupted_answer="20",
        injected_final="20",
        injected_final_correct=False,
        validation_evidence={},
        changes=[],
    )
    assert classify(e)[0] == "reproduced"


def test_f1_omission_signature():
    e = _ev(
        kind="F1",
        changes=[{"kind": "fact", "original": "Sarah has 9 books", "mutated": None}],
        validation_evidence={"lost": ["9"]},
        injected_text="Joseph has some books",
        identity_text="Sarah has 9 books",
    )
    assert classify(e)[0] == "reproduced"
    e2 = _ev(kind="F1", changes=[], validation_evidence={"lost": ["9"]}, identity_text="no number")
    assert classify(e2)[1].get("f1_measurable_units") == []


# --------------------------------------------------------------------------- traffic
METRICS = (
    'vllm:num_requests_running{engine="0"} 0.0\n'
    'vllm:num_requests_waiting{engine="0"} 0.0\n'
    'vllm:request_success_total{finished_reason="stop"} 10.0\n'
    'vllm:request_success_total{finished_reason="length"} 2.0\n'
)


def test_parse_vllm_metrics():
    assert parse_vllm_metrics(METRICS) == {"success_total": 12.0, "running": 0.0, "waiting": 0.0}
    with pytest.raises(TrafficMonitorError):
        parse_vllm_metrics("nothing here")


def test_traffic_monitor_positive_start_and_guard(tmp_path):
    state = {"n": 0.0}
    mon = TrafficMonitor(
        lambda: {"success_total": state["n"], "running": 0.0, "waiting": 0.0},
        tmp_path / "t.jsonl",
        0.01,
    )
    mon.start()
    state["n"] = 5.0
    rep = mon.stop(own_calls=5)
    assert rep["clean"] and rep["counter_delta"] == 5 and rep["samples"] >= 2
    assert (tmp_path / "t.jsonl").read_text().count("\n") == rep["samples"]


def test_traffic_monitor_detects_foreign_requests(tmp_path):
    state = {"n": 0.0}
    mon = TrafficMonitor(
        lambda: {"success_total": state["n"], "running": 0.0, "waiting": 0.0},
        tmp_path / "t.jsonl",
        0.01,
    )
    mon.start()
    state["n"] = 7.0
    rep = mon.stop(own_calls=5)
    assert not rep["clean"] and rep["unexplained_requests"] == 2


def test_traffic_monitor_refuses_unconfirmed_start(tmp_path):
    def broken():
        raise OSError("unreachable")

    with pytest.raises(TrafficMonitorError):
        TrafficMonitor(broken, tmp_path / "t.jsonl").start()
    busy = TrafficMonitor(
        lambda: {"success_total": 1.0, "running": 2.0, "waiting": 0.0}, tmp_path / "b.jsonl"
    )
    with pytest.raises(TrafficMonitorError):
        busy.start()


def test_fraction_import_used():
    assert Fraction(1, 2) == Fraction("0.5")
