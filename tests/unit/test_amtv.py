"""P11 AMTV reference architecture invariants (D-062)."""

from __future__ import annotations

import dataclasses

import pytest

from multiagentfailbench.amtv import (
    BudgetManager,
    Candidate,
    CandidateSelector,
    DisagreementDetector,
    FailureInjector,
    RecoveryController,
    SVResult,
    TraceRecorder,
)


def C(cid, key, calls=1):
    return Candidate(cid=cid, source=cid, answer=key, key=key, view={"answer": key}, calls=calls)


class Pool:
    def __init__(self, items):
        self.items = items
        self.asked = []

    def generate(self, task_id, slot):
        self.asked.append(slot)
        return self.items[slot]


class SV:
    calls_per_compare = 2

    def __init__(self, sel, delta=None):
        self.sel, self.delta, self.seen = sel, delta, []

    def compare(self, task_id, first, second):
        self.seen.append((first, second))
        return SVResult("SV", self.sel, self.delta, 2)


def test_agreement_returns_executor_without_escalation():
    a = C("A", "5", 2)
    ctl = RecoveryController(
        DisagreementDetector("math"), Pool({"resample:1": C("B", "5")}), SV("second")
    )
    d = ctl.run("t", a, BudgetManager(4))
    assert d.final is a and not d.escalated and d.extra_calls == 1


def test_disagreement_escalates_and_selects_existing_candidate_only():
    a, b = C("A", "5"), C("B", "7")
    sv = SV("second", 2.0)
    ctl = RecoveryController(DisagreementDetector("math"), Pool({"resample:1": b}), sv, tau=1.0)
    d = ctl.run("t", a, BudgetManager(4))
    assert d.final is b and d.escalated and d.extra_calls == 3
    assert d.final in (a, b)  # never a new answer


def test_unresolved_goes_to_third_sample_majority_and_ties_keep_A():
    a, b, c = C("A", "5"), C("B", "7"), C("C", "7")
    pool = Pool({"resample:1": b, "resample:2": c})
    d = RecoveryController(DisagreementDetector("math"), pool, SV("second", 0.2), tau=1.0).run(
        "t", a, BudgetManager(4)
    )
    assert d.final.key == "7" and "REQUEST_THIRD_SAMPLE" in d.action_path
    pool2 = Pool({"resample:1": C("B", "7"), "resample:2": C("C", "9")})
    d2 = RecoveryController(DisagreementDetector("math"), pool2, None).run("t", a, BudgetManager(4))
    assert d2.final is a and d2.unresolved


def test_budget_is_hard_and_zero_budget_keeps_executor():
    a = C("A", "5")
    d = RecoveryController(DisagreementDetector("math"), Pool({}), SV("first")).run(
        "t", a, BudgetManager(0)
    )
    assert d.final is a and d.extra_calls == 0
    bm = BudgetManager(1)
    bm.charge(1)
    with pytest.raises(RuntimeError):
        bm.charge(1)


def test_candidates_are_immutable_and_l3_mutates_only_a_copy():
    a, b = C("A", "5"), C("B", "7")
    with pytest.raises(dataclasses.FrozenInstanceError):
        a.answer = "x"  # type: ignore[misc]
    sv = SV("first", 3.0)
    mut = lambda x: FailureInjector.copy_with_view(x, {"answer": "6"}, "6", "6")  # noqa: E731
    d = RecoveryController(
        DisagreementDetector("math"), Pool({"resample:1": b}), sv, tau=1.0, sv_filter=mut
    ).run("t", a, BudgetManager(4))
    assert sv.seen[0][0].key == "6"  # verifier saw the mutated copy
    assert d.final is a and a.key == "5"  # preserved original returned


def test_selector_ties_and_paraphrase_flag():
    a, b, c = C("A", "1"), C("B", "2"), C("C", "3")
    assert CandidateSelector.majority([a, b, c], prefer=a) is a
    det = DisagreementDetector("qa")
    assert det.possible_paraphrase(C("x", "paris"), C("y", "paris france"))
    assert not det.possible_paraphrase(C("x", "paris"), C("y", "paris"))


def test_trace_is_hash_chained():
    r = TraceRecorder()
    r.emit("a", x=1)
    r.emit("b", y=2)
    assert r.events[1]["prev"] == r.events[0]["hash"]


def test_l4_flip_is_labelled():
    f = FailureInjector.flip_decision(SVResult("SV2", "first", 1.5, 4))
    assert f.selection == "second" and f.score_delta == -1.5 and f.detail["l4_flipped"]
