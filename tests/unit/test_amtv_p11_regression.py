"""P11 regression tests for the AMTV controller (B10): budget caps, determinism, label isolation,
and the generator never receiving candidate A."""

from __future__ import annotations

import dataclasses
import inspect
import itertools

from multiagentfailbench.amtv import (
    BudgetManager,
    Candidate,
    DisagreementDetector,
    RecoveryController,
    SVResult,
)

FORBIDDEN = {
    "ok",
    "correct",
    "label",
    "reference",
    "gold",
    "severity",
    "fault",
    "outcome",
    "score_truth",
}


def C(cid, key, calls=1):
    return Candidate(cid=cid, source=cid, answer=key, key=key, view={"answer": key}, calls=calls)


class Gen:
    def __init__(self, keys):
        self.keys = keys
        self.calls = []

    def generate(self, task_id, slot):
        # The generator interface receives only (task_id, slot): never candidate A.
        self.calls.append((task_id, slot))
        return C(slot, self.keys[slot])


class SV:
    calls_per_compare = 2

    def __init__(self, sel):
        self.sel = sel

    def compare(self, task_id, first, second):
        return SVResult("SV", self.sel, None, 2)


def test_extra_calls_never_exceed_any_budget_for_all_key_and_sv_patterns():
    keys = ["1", "2", "3"]
    for b_key, c_key, sel, budget in itertools.product(
        keys, keys, ["first", "second", "abstain", "unresolved"], range(0, 7)
    ):
        g = Gen({"resample:1": b_key, "resample:2": c_key})
        d = RecoveryController(DisagreementDetector("math"), g, SV(sel)).run(
            "t", C("A", "1", 2), BudgetManager(budget)
        )
        assert d.extra_calls <= budget
        assert d.action_path[-1] == "STOP"
        # final is always an existing candidate (or None only when abstaining)
        assert d.final is not None and d.final.cid in {"A", "resample:1", "resample:2"}


def test_controller_is_deterministic():
    runs = []
    for _ in range(3):
        g = Gen({"resample:1": "2", "resample:2": "3"})
        d = RecoveryController(DisagreementDetector("qa"), g, SV("unresolved")).run(
            "t", C("A", "1", 2), BudgetManager(9)
        )
        runs.append((tuple(d.action_path), d.final.cid, d.extra_calls))
    assert len(set(runs)) == 1


def test_controller_interfaces_expose_no_label_channel():
    fields = {f.name for f in dataclasses.fields(Candidate)}
    assert not (fields & FORBIDDEN)
    params = set(inspect.signature(RecoveryController.run).parameters) | set(
        inspect.signature(RecoveryController.__init__).parameters
    )
    assert not (params & FORBIDDEN)


def test_amtv_package_does_not_import_evaluators_or_references():
    import multiagentfailbench.amtv as amtv
    import multiagentfailbench.amtv.strong as strong

    for mod in (amtv, strong):
        src = inspect.getsource(mod)
        assert "evaluators" not in src
        assert "ReferenceStore" not in src
