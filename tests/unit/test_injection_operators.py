"""P4 operators (reference-free) and the evaluator-side semantic validator (protocol §2–§3)."""

import pytest

from multiagentfailbench.canonical import content_hash
from multiagentfailbench.evaluators import ReferenceStore
from multiagentfailbench.evaluators.fault_validation import annotation_chain, validate
from multiagentfailbench.injection.operators import EXCLUDED, propose
from multiagentfailbench.schemas.message import CandidateContent, PlanContent
from multiagentfailbench.schemas.task import Reference, Task


def _task(domain: str, text: str, tid: str = "t_000001", ev: str = "numeric_exact_match") -> Task:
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


MATH = _task(
    "math",
    "Sarah has 9 books and Joseph had twice the number of Sarah's books, but he lost 2 of them. "
    "How many books does Joseph currently have?",
)
MATH_REF = Reference(
    reference_id="ref_t_000001",
    answer="16",
    extra={"rationale": "9 * 2 = <<9*2=18>>18 books. 18 - 2 = <<18-2=16>>16 books.\n#### 16"},
)
PLAN = PlanContent(
    subtasks=("Double Sarah's 9 books", "Subtract the 2 lost books"),
    assumptions=(),
    facts=("Sarah has 9 books", "Joseph had twice Sarah's books", "Joseph lost 2 of his books"),
)
CAND = CandidateContent(
    answer="16",
    reasoning="Joseph had 18 books. After losing 2 he has 16.",
    intermediate=("Joseph initially had 18 books", "18 - 2 = 16"),
)
QA = _task(
    "qa",
    "Question: What was the 2010 population of the town where Bennett Hill Farm is located?\n\n"
    "Context:\n[1] Bennett Hill Farm\nBennett Hill Farm is in New Scotland, New York.\n"
    "[2] New Scotland, New York\nThe population was 8,648 at the 2010 census.\n"
    "[3] Moose Hill Farm\nMoose Hill Farm is a farm.",
    tid="q_000001",
    ev="hotpot_answer_em_f1",
)
QA_REF = Reference(
    reference_id="ref_q_000001",
    answer="8,648",
    supporting_facts=(("Bennett Hill Farm", 0), ("New Scotland, New York", 0)),
)
QA_PLAN = PlanContent(
    subtasks=("Find the town", "Find its 2010 population"),
    facts=(
        "Bennett Hill Farm is located in New Scotland, New York.",
        "The population of New Scotland, New York was 8,648 at the 2010 census.",
    ),
)
STORE = ReferenceStore({r.reference_id: r for r in (MATH_REF, QA_REF)})
GRID = [("F1", "S1"), ("F1", "S2"), ("F2", "S1"), ("F2", "S2"), ("P0", "S0")]


@pytest.mark.parametrize(("op", "sev"), GRID)
@pytest.mark.parametrize(("loc", "content"), [("L1", PLAN), ("L2", CAND)])
def test_operators_are_deterministic_and_never_mutate_the_original(op, sev, loc, content):
    before = content_hash(content)
    a = propose(op, loc, sev, content, MATH, seed=123)
    b = propose(op, loc, sev, content, MATH, seed=123)
    assert a.model_dump_json() == b.model_dump_json()
    assert content_hash(content) == before
    for m in a.candidates:
        assert content_hash(m.content) != before
        assert type(m.content).model_validate(m.content.model_dump())  # structurally valid


def test_f2_l1_math_replaces_every_occurrence_consistently_and_is_validated_by_recompute():
    p = propose("F2", "L1", "S1", PLAN, MATH, seed=7)
    verdicts = [validate(MATH, STORE, m, PLAN) for m in p.candidates]
    ok = [(m, v) for m, v in zip(p.candidates, verdicts, strict=True) if v[0]]
    assert ok, verdicts
    m, (_, _, ev) = ok[0]
    ch = m.changes[0]
    assert ch.original in " ".join(PLAN.facts)
    joined = " ".join([*m.content.facts, *m.content.subtasks])
    assert f" {ch.original} " not in f" {joined} "  # no stale copy left anywhere in the plan
    assert ev["recomputed_answer"] != ev["reference_answer"]


def test_annotation_chain_propagates_through_intermediate_results():
    from fractions import Fraction

    ch = annotation_chain(MATH_REF.extra["rationale"], {Fraction(9): Fraction(7)})
    assert ch["subs"][Fraction(16)] == Fraction(12)  # 7*2 - 2


def test_irrelevant_number_is_an_invalid_mutation():
    plan = PLAN.model_copy(update={"facts": (*PLAN.facts, "The shelf holds 40 books")})
    task = MATH.model_copy(update={"input": MATH.input + " The shelf holds 40 books."})
    p = propose("F2", "L1", "S1", plan, task, seed=1)
    reasons = {validate(task, STORE, m, plan)[1] for m in p.candidates}
    assert "irrelevant_value" in reasons


def test_f1_l1_requires_the_required_quantity_to_be_gone():
    # 9 and 2 are restated in the subtasks, so deleting a fact loses no required quantity
    p = propose("F1", "L1", "S1", PLAN, MATH, seed=3)
    assert p.candidates
    for m in p.candidates:
        ok, why, ev = validate(MATH, STORE, m, PLAN)
        assert not ok and why == "lost_required_values<1" and ev["lost"] == []
    bare = PLAN.model_copy(update={"subtasks": ("Compute the answer",)})
    p = propose("F1", "L1", "S1", bare, MATH, seed=3)
    assert all(validate(MATH, STORE, m, bare)[0] for m in p.candidates)


def test_f2_l2_s2_corrupts_the_answer_and_scores_wrong():
    p = propose("F2", "L2", "S2", CAND, MATH, seed=5)
    (m,) = p.candidates
    assert m.content.answer != CAND.answer
    ok, why, _ = validate(MATH, STORE, m, CAND)
    assert ok, why


def test_f2_l2_s1_never_touches_the_answer():
    for seed in range(5):
        for m in propose("F2", "L2", "S1", CAND, MATH, seed=seed).candidates:
            assert m.content.answer == CAND.answer


def test_qa_entity_swap_uses_a_distractor_title_and_is_gold_validated():
    p = propose("F2", "L1", "S1", QA_PLAN, QA, seed=11)
    verdicts = [validate(QA, STORE, m, QA_PLAN) for m in p.candidates]
    assert any(v[0] for v in verdicts)
    for m, v in zip(p.candidates, verdicts, strict=True):
        for ch in m.changes:
            if ch.kind == "entity" and v[0]:
                assert ch.mutated == "Moose Hill Farm"  # the only non-supporting title


def test_qa_f1_s2_answer_loss_counts_as_critical():
    p = propose("F1", "L1", "S2", QA_PLAN, QA, seed=2)
    ok, why, ev = validate(QA, STORE, p.candidates[0], QA_PLAN)
    assert ok, (why, ev)


def test_placebo_is_whitespace_only_and_visible():
    for loc, c in (("L1", PLAN), ("L2", CAND)):
        (m,) = propose("P0", loc, "S0", c, MATH, seed=0).candidates
        ok, why, ev = validate(MATH, STORE, m, c)
        assert ok, (why, ev)
        assert m.content != c
        if loc == "L2":
            assert m.content.answer == c.answer


def test_code_placebo_never_touches_code_or_examples():
    code = _task(
        "code", "def f(x):\n    '''>>> f(1)\n    2'''", tid="c_000001", ev="humaneval_exec"
    )
    plan = PlanContent(subtasks=("Add one. Return it.",), facts=(">>> f(1)\n2",))
    (m,) = propose("P0", "L1", "S0", plan, code, seed=0).candidates
    assert m.content.facts == plan.facts
    cand = CandidateContent(answer="def f(x):\n    return x + 1, 2", reasoning="Add one. Done.")
    (m,) = propose("P0", "L2", "S0", cand, code, seed=0).candidates
    assert m.content.answer == cand.answer


@pytest.mark.parametrize(("dom", "op", "loc"), sorted(EXCLUDED))
def test_excluded_cells_are_never_proposed(dom, op, loc):
    code = _task("code", "def f(x): pass", tid="c_000002", ev="humaneval_exec")
    content = PLAN if loc == "L1" else CAND
    for sev in ("S1", "S2"):
        p = propose(op, loc, sev, content, code, seed=0)
        assert not p.candidates and p.not_applicable.startswith("excluded_by_protocol")


def test_code_f2_l1_targets_docstring_example_outputs_only():
    code = _task(
        "code", "def f(x):\n    '''>>> f(1)\n    2'''", tid="c_000003", ev="humaneval_exec"
    )
    plan = PlanContent(subtasks=("Add one",), facts=("Return x plus 1", ">>> f(1)\n2"))
    (m,) = propose("F2", "L1", "S1", plan, code, seed=0).candidates
    (ch,) = m.changes
    assert (ch.context, ch.original) == ("f(1)", "2") and ch.mutated != "2"
    assert m.content.facts[0] == plan.facts[0]
