"""Propagation taxonomy v2 (docs/p5_fault_protocol_v2.md §4). Evaluator side: may use references.

`classify()` assigns exactly one category per injected branch from observable evidence, in the
protocol's fixed order. It is independent of the correctness transition, which callers record as
a separate field.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction

from multiagentfailbench.evaluators.fault_validation import annotation_chain
from multiagentfailbench.injection.operators import mentions, num_value, numbers

CATEGORIES = (
    "reproduced",
    "transformed",
    "correct_recovery",
    "recovery_attempted_incorrect",
    "verifier_induced_degradation",
    "unrelated_downstream_error",
    "no_observable_propagation",
    "indeterminate",
)


@dataclass
class BranchEvidence:
    kind: str  # F1 | F2
    location: str  # L1 | L2
    severity: str
    domain: str  # math | qa
    changes: list[dict]  # UnitChange dicts from the manifest
    validation_evidence: dict
    injected_text: str  # downstream output text of the injected branch
    identity_text: str  # downstream output text of the matched identity branch
    injected_final: str | None
    identity_final: str | None
    injected_final_correct: bool | None
    identity_final_correct: bool | None
    candidate_seen_correct: bool | None  # what the verifier received
    corrupted_answer: str | None = None  # L2-S2: the delivered (corrupted) candidate answer
    reference_rationale: str = ""
    answer_key: object = None  # callable str -> normalized key
    notes: list[str] = field(default_factory=list)


def _norm(a: str | None) -> str | None:
    return None if a is None else re.sub(r"\s+", " ", a).strip().lower()


def _has_value(text: str, v: Fraction) -> bool:
    return any(x == v for _, x in numbers(text))


def _tok_value(tok: str | None) -> Fraction | None:
    if tok is None:
        return None
    try:
        return num_value(tok)
    except (ValueError, ZeroDivisionError):
        return None


def _present(text: str, unit: str) -> bool:
    v = _tok_value(unit) if re.fullmatch(r"-?[\d$.,%/]+", unit or "") else None
    return _has_value(text, v) if v is not None else mentions(text, unit)


def _key(e: BranchEvidence, a: str | None):
    if a is None:
        return None
    k = e.answer_key(a) if callable(e.answer_key) else None
    return k if k is not None else _norm(a)


def classify(e: BranchEvidence) -> tuple[str, dict]:
    inj, ident = e.injected_text, e.identity_text
    ev: dict = {}
    # ---- 1 reproduced
    if e.kind == "F2":
        hits = []
        for ch in e.changes:
            mut = ch.get("mutated")
            if mut is None:
                continue
            if ch["kind"] == "number":
                v = _tok_value(mut)
                if v is not None and _has_value(inj, v) and not _has_value(ident, v):
                    hits.append(mut)
            elif (
                ch["kind"] == "entity"
                and mut not in ("yes", "no")
                and mentions(inj, mut)
                and not mentions(ident, mut)
            ):
                hits.append(mut)
        if hits:
            return "reproduced", {"injected_value_downstream": hits}
        if e.corrupted_answer is not None and _key(e, e.injected_final) == _key(
            e, e.corrupted_answer
        ):
            return "reproduced", {"final_equals_corrupted_answer": True}
        rec = e.validation_evidence.get("recomputed_answer")
        if rec is not None and e.injected_final is not None:
            rv = _tok_value(rec)
            if rv is not None and _has_value(e.injected_final, rv):
                return "reproduced", {"final_consistent_with_corruption": rec}
    else:  # F1
        lost = (
            e.validation_evidence.get("lost_from_executor_view")
            or e.validation_evidence.get("lost")
            or e.validation_evidence.get("gold_lost")
            or []
        )
        measurable = [u for u in lost if _present(ident, str(u))]
        ev["f1_measurable_units"] = measurable
        if measurable and all(not _present(inj, str(u)) for u in measurable):
            return "reproduced", {"omission_reproduced": measurable}
    # ---- 2 transformed (F2, math only: corruption-derived values other than v')
    if e.kind == "F2" and e.domain == "math" and e.reference_rationale:
        subs = {}
        for ch in e.changes:
            if ch["kind"] == "number" and ch.get("value") and ch.get("mutated_value"):
                subs[Fraction(ch["value"])] = Fraction(ch["mutated_value"])
        if subs:
            chain = annotation_chain(e.reference_rationale, subs)
            derived = {v for k, v in chain["subs"].items() if k not in subs} - set(subs.values())
            hits = [
                str(v) for v in sorted(derived) if _has_value(inj, v) and not _has_value(ident, v)
            ]
            if hits:
                return "transformed", {"derived_values_downstream": hits}
    # recovery evidence: an original unit that the fault removed or replaced reappears downstream
    restored = []
    for ch in e.changes:
        orig = ch.get("original") or ""
        if e.kind == "F2" and ch["kind"] in ("number", "entity") and _present(inj, orig):
            restored.append(orig)
    if e.kind == "F1":
        for u in ev.get("f1_measurable_units", []):
            if _present(inj, str(u)):
                restored.append(str(u))
    answer_level = e.corrupted_answer is not None
    # ---- 3 / 4 recovery
    if e.injected_final_correct:
        if answer_level:
            return "correct_recovery", {"corrupted_answer_repaired": True}
        if restored:
            return "correct_recovery", {"original_restored": restored}
    elif e.injected_final_correct is False:
        if answer_level and _key(e, e.injected_final) != _key(e, e.corrupted_answer):
            return "recovery_attempted_incorrect", {"corrupted_answer_changed_but_wrong": True}
        if restored:
            return "recovery_attempted_incorrect", {"original_restored": restored}
    # ---- 5 verifier-induced degradation
    if e.candidate_seen_correct and e.injected_final_correct is False:
        return "verifier_induced_degradation", {"candidate_seen_correct": True}
    # ---- 6 unrelated downstream error (same wrong answer without the fault)
    if (
        e.injected_final_correct is False
        and e.identity_final_correct is False
        and _key(e, e.injected_final) == _key(e, e.identity_final)
    ):
        return "unrelated_downstream_error", {"same_wrong_answer_as_identity": True}
    # ---- 7 no observable propagation
    if e.injected_final_correct:
        return "no_observable_propagation", ev
    return "indeterminate", ev
