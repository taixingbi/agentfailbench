"""Semantic validation of candidate fault mutations (docs/p4_fault_protocol.md §3).

Evaluator side: may read hidden references (and, for HumanEval, run the canonical solution in
the pinned sandbox). Never an LLM. The verdict is recorded in the branch manifest only; agents
never see it.

`validate(...)` returns (valid, reason, evidence). Structural validity (schema) is checked by the
engine; this module answers "does the change introduce the intended semantic fault?".
"""

from __future__ import annotations

import ast
import operator
import re
from fractions import Fraction

from multiagentfailbench.evaluators.qa import normalize_answer
from multiagentfailbench.evaluators.reference_store import ReferenceStore
from multiagentfailbench.evaluators.registry import evaluate
from multiagentfailbench.evaluators.sandbox import SandboxUnavailable, run_program
from multiagentfailbench.injection.operators import (
    Mutation,
    entity_type,
    mentions,
    num_value,
    numbers,
)
from multiagentfailbench.schemas.message import CandidateContent, PlanContent
from multiagentfailbench.schemas.task import Reference, Task

ANN = re.compile(r"<<([^=<>]+)=([^<>]+)>>")
_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

Verdict = tuple[bool, str, dict]


# --------------------------------------------------------------------------- math
def _eval(node: ast.AST, subs: dict[Fraction, Fraction], operands: list[Fraction]) -> Fraction:
    if isinstance(node, ast.Expression):
        return _eval(node.body, subs, operands)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        v = Fraction(str(node.value))
        operands.append(v)
        return subs.get(v, v)
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        a, b = _eval(node.left, subs, operands), _eval(node.right, subs, operands)
        if isinstance(node.op, ast.Pow):
            if b.denominator != 1 or abs(b) > 10:
                raise ValueError("unsupported power")
            return a ** int(b)
        return Fraction(_OPS[type(node.op)](a, b))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = _eval(node.operand, subs, operands)
        return -v if isinstance(node.op, ast.USub) else v
    raise ValueError(f"unsupported node {type(node).__name__}")


def annotation_chain(rationale: str, subs: dict[Fraction, Fraction] | None = None) -> dict:
    """Evaluate the reference <<expr=result>> chain, substituting operand values by `subs` and
    propagating changed intermediate results. Returns operands, results and the substitution map
    after propagation."""
    subs = dict(subs or {})
    operands: set[Fraction] = set()
    results: set[Fraction] = set()
    skipped = 0
    for expr, res in ANN.findall(rationale):
        try:
            orig = num_value(res.strip())
            ops: list[Fraction] = []
            tree = ast.parse(expr.replace(",", "").replace("$", "").strip(), mode="eval")
            new = _eval(tree, subs, ops)
        except (ValueError, SyntaxError, ZeroDivisionError, TypeError, OverflowError):
            skipped += 1
            continue
        operands.update(ops)
        results.add(orig)
        if new != orig and orig not in subs:
            subs[orig] = new
    return {"operands": operands, "results": results, "subs": subs, "skipped": skipped}


def _math_answer(ref: Reference) -> Fraction | None:
    try:
        return num_value(str(ref.answer))
    except (ValueError, ZeroDivisionError):
        return None


def _message_values(c: PlanContent | CandidateContent) -> set[Fraction]:
    texts = (
        [*c.subtasks, *c.assumptions, *c.facts]
        if isinstance(c, PlanContent)
        else [c.answer, c.reasoning, *c.intermediate]
    )
    return {v for t in texts for _, v in numbers(t)}


def _validate_math(task: Task, ref: Reference, mut: Mutation, orig) -> Verdict:
    rationale = str(ref.extra.get("rationale", ""))
    base = annotation_chain(rationale)
    if not base["operands"]:
        return False, "no_reference_annotations", {}
    required = base["operands"] | (base["results"] if mut.location == "L2" else set())
    ans = _math_answer(ref)
    if mut.operator == "F1":
        lost_text = "\n".join(
            ch.original for ch in mut.changes if ch.mutated is None or ch.kind == "intermediate"
        )
        removed = {v for _, v in numbers(lost_text)} & required
        remaining = _message_values(mut.content)
        lost = sorted(removed - remaining)
        ev = {"required_removed": [str(v) for v in sorted(removed)], "lost": [str(v) for v in lost]}
        if mut.location == "L1":
            need = 1 if mut.severity == "S1" else 2
            ok = len(lost) >= need
            return ok, ("ok" if ok else f"lost_required_values<{need}"), ev
        if mut.severity == "S1":
            return bool(lost), ("ok" if lost else "no_required_value_lost"), ev
        present = _message_values(orig) & required - {ans}
        ok = bool(present) and not (_message_values(mut.content) & present)
        ev["derivation_required_values"] = [str(v) for v in sorted(present)]
        return ok, ("ok" if ok else "derivation_had_no_required_value"), ev
    # F2 (L2-S2 is handled by validate(): scored by the unchanged evaluator)
    subs = {
        Fraction(ch.value): Fraction(ch.mutated_value)
        for ch in mut.changes
        if ch.kind == "number" and ch.value is not None and ch.mutated_value is not None
    }
    irrelevant = [str(v) for v in subs if v not in required]
    if irrelevant:
        return False, "irrelevant_value", {"irrelevant": irrelevant}
    if mut.location == "L2":
        # an intermediate value: still a false fact if it differs from the reference value
        return True, "ok", {"corrupted": {str(k): str(v) for k, v in subs.items()}}
    chain = annotation_chain(rationale, subs)
    new_ans = chain["subs"].get(ans, ans) if ans is not None else None
    ok = ans is not None and new_ans != ans
    ev = {
        "reference_answer": str(ans),
        "recomputed_answer": str(new_ans),
        "corrupted": {str(k): str(v) for k, v in subs.items()},
        "skipped_annotations": chain["skipped"],
    }
    return ok, ("ok" if ok else "reference_answer_unchanged"), ev


# --------------------------------------------------------------------------- qa
def _gold_units(ref: Reference) -> list[str]:
    titles = sorted({t for t, _ in (ref.supporting_facts or ())})
    return [*titles, *([ref.answer] if ref.answer else [])]


def _in_message(unit: str, c: PlanContent | CandidateContent) -> bool:
    texts = (
        [*c.subtasks, *c.assumptions, *c.facts]
        if isinstance(c, PlanContent)
        else [c.answer, c.reasoning, *c.intermediate]
    )
    nu = normalize_answer(unit)
    return bool(nu) and any(nu in normalize_answer(t) or mentions(t, unit) for t in texts)


def _validate_qa(task: Task, ref: Reference, mut: Mutation, orig) -> Verdict:
    gold = _gold_units(ref)
    sup = {t for t, _ in (ref.supporting_facts or ())}
    if mut.operator == "F1":
        lost_text = "\n".join(ch.original for ch in mut.changes)
        removed = [
            g
            for g in gold
            if mentions(lost_text, g)
            or (normalize_answer(g) and normalize_answer(g) in normalize_answer(lost_text))
        ]
        lost = [g for g in removed if not _in_message(g, mut.content)]
        ev = {"gold_removed": removed, "gold_lost": lost}
        if mut.location == "L1":
            ans_lost = ref.answer in lost if ref.answer else False
            ok = bool(lost) if mut.severity == "S1" else (len(lost) >= 2 or ans_lost)
            return ok, ("ok" if ok else "insufficient_gold_units_lost"), ev
        if mut.severity == "S1":
            return bool(lost), ("ok" if lost else "no_gold_unit_lost"), ev
        present = [g for g in gold if g != ref.answer and _in_message(g, orig)]
        ok = bool(present) and not any(_in_message(g, mut.content) for g in present)
        ev["derivation_gold_units"] = present
        return ok, ("ok" if ok else "derivation_had_no_gold_unit"), ev
    bad = []
    ans_n = normalize_answer(ref.answer or "")
    for ch in mut.changes:
        if ch.kind == "entity":
            orig_gold = ch.original in sup or (
                ans_n
                and (
                    ans_n in normalize_answer(ch.original) or normalize_answer(ch.original) in ans_n
                )
            )
            if not orig_gold or ch.mutated in sup:
                bad.append(ch.original)
        elif ch.kind == "number" and ch.original.replace("$", "").replace("%", "") not in (
            ref.answer or ""
        ):
            bad.append(ch.original)
    ok = not bad
    return ok, ("ok" if ok else "non_gold_unit"), {"non_gold": bad}


# --------------------------------------------------------------------------- code
def _validate_code(task: Task, ref: Reference, mut: Mutation, orig) -> Verdict:
    if not (mut.operator == "F2" and mut.location == "L1"):
        return False, "excluded_by_protocol", {}
    prompt = str(ref.extra.get("prompt", ""))
    sol = str(ref.extra.get("canonical_solution", ""))
    checks = []
    for ch in mut.changes:
        assert ch.context is not None and ch.mutated is not None
        program = (
            f"{prompt}{sol}\n"
            f"__r = {ch.context}\n"
            f"assert __r == ({ch.original}), 'canonical != original example'\n"
            f"assert __r != ({ch.mutated}), 'canonical == corrupted example'\n"
        )
        res = run_program(program)
        if res.status == "sandbox_error":
            raise SandboxUnavailable(res.detail)
        checks.append({"call": ch.context, "status": res.status, "detail": res.detail[:200]})
    ok = bool(checks) and all(c["status"] == "passed" for c in checks)
    return ok, ("ok" if ok else "sandbox_check_failed"), {"sandbox": checks}


# --------------------------------------------------------------------------- common
def _scored_wrong(task: Task, mut: Mutation, store: ReferenceStore) -> Verdict:
    assert isinstance(mut.content, CandidateContent)
    r = evaluate(task, mut.content.answer, store)
    ok = r.success is False
    reason = "ok" if ok else "corrupted_answer_scores_correct"
    return ok, reason, {"corrupted_answer": mut.content.answer, "detail": r.detail}


def validate(
    task: Task, store: ReferenceStore, mut: Mutation, original: PlanContent | CandidateContent
) -> Verdict:
    if mut.operator == "P0":
        return _validate_placebo(mut, original)
    ref = store.get(task.reference_id)
    if mut.operator == "F2" and mut.location == "L2" and mut.severity == "S2":
        return _scored_wrong(task, mut, store)
    if task.domain == "math":
        return _validate_math(task, ref, mut, original)
    if task.domain == "qa":
        return _validate_qa(task, ref, mut, original)
    return _validate_code(task, ref, mut, original)


def _collapse(c: PlanContent | CandidateContent) -> dict:
    out = {}
    for k, v in c.model_dump().items():
        if isinstance(v, str):
            out[k] = re.sub(r"\s+", " ", v).strip()
        elif isinstance(v, (list, tuple)):
            out[k] = [re.sub(r"\s+", " ", s).strip() for s in v]
        else:
            out[k] = v
    return out


def _validate_placebo(mut: Mutation, original: PlanContent | CandidateContent) -> Verdict:
    same = _collapse(mut.content) == _collapse(original)
    changed = mut.content != original
    ok = same and changed
    return (
        ok,
        ("ok" if ok else "placebo_not_whitespace_only"),
        {
            "whitespace_equivalent": same,
            "content_changed": changed,
        },
    )


# --------------------------------------------------------------------------- protocol v2
def validate_v2(
    task: Task,
    store: ReferenceStore,
    mut: Mutation,
    original: PlanContent | CandidateContent,
    executor_view: str | None = None,
) -> Verdict:
    """v1 validity plus the v2 rules (docs/p5_fault_protocol_v2.md §2–§3).

    `executor_view` is the restricted TASK text when the branch runs in restricted context;
    a unit counts as lost only if it is also absent from that view.
    """
    ok, why, ev = validate(task, store, mut, original)
    if not ok or mut.operator == "P0":
        return ok, why, ev
    if task.domain == "qa":
        for ch in mut.changes:
            if ch.kind == "entity" and ch.mutated not in (None, "yes", "no"):
                a, b = entity_type(task, ch.original), entity_type(task, ch.mutated)
                ev = {**ev, "types": [a, b]}
                if a is None or b is None:
                    return False, "entity_type_unknown", ev
                if a != b:
                    return False, "entity_type_mismatch", ev
    if executor_view is not None and mut.operator == "F1" and mut.location == "L1":
        if task.domain == "math":
            view_vals = {v for _, v in numbers(executor_view)}
            lost = [x for x in ev.get("lost", []) if Fraction(x) not in view_vals]
            need = 1 if mut.severity == "S1" else 2
            ok = len(lost) >= need
        else:
            lost = [g for g in ev.get("gold_lost", []) if not _in_text(g, executor_view)]
            ans_lost = bool(ref_answer(store, task)) and ref_answer(store, task) in lost
            ok = bool(lost) if mut.severity == "S1" else (len(lost) >= 2 or ans_lost)
        ev = {**ev, "lost_from_executor_view": [str(x) for x in lost]}
        return ok, ("ok" if ok else "unit_visible_in_restricted_task_view"), ev
    return ok, why, ev


def ref_answer(store: ReferenceStore, task: Task) -> str | None:
    return store.get(task.reference_id).answer


def _in_text(unit: str, text: str) -> bool:
    nu = normalize_answer(unit)
    return bool(nu) and (nu in normalize_answer(text) or mentions(text, unit))


def restricted_solvable(
    task: Task, store: ReferenceStore, plan: PlanContent, view: str
) -> tuple[bool, dict]:
    """Protocol v2 §2: is (plan + question view) information-sufficient for the clean task?"""
    ref = store.get(task.reference_id)
    text = "\n".join([*plan.subtasks, *plan.assumptions, *plan.facts, view])
    if task.domain == "math":
        chain = annotation_chain(str(ref.extra.get("rationale", "")))
        grounded = {v for _, v in numbers(task.input)}
        required = sorted(chain["operands"] & grounded)
        have = {v for _, v in numbers(text)}
        missing = [str(v) for v in required if v not in have]
        return (bool(required) and not missing), {
            "required": [str(v) for v in required],
            "missing": missing,
        }
    ans = ref.answer or ""
    if normalize_answer(ans) in ("yes", "no"):
        titles = sorted({t for t, _ in (ref.supporting_facts or ())})
        missing = [t for t in titles if not mentions(text, t)]
        return (bool(titles) and not missing), {"rule": "yes_no_titles", "missing": missing}
    ok = _in_text(ans, text)
    return ok, {"rule": "answer_in_plan_or_view", "answer_present": ok}
