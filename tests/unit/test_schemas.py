import json

import pytest
from pydantic import ValidationError

from multiagentfailbench.canonical import canonical_json, content_hash, derive_seed
from multiagentfailbench.schemas import (
    CandidateContent,
    FaultSpec,
    InjectionResult,
    Message,
    PlanContent,
    Task,
    Usage,
    UsageTotals,
    VerdictContent,
)


def _plan_msg(**kw) -> Message:
    return Message.create(
        message_id="run_a.m000",
        run_id="run_a",
        sender="planner",
        receiver="executor",
        sequence=0,
        content=PlanContent(facts=("a", "b")),
        **kw,
    )


def test_canonical_json_is_key_order_independent():
    assert canonical_json({"b": 1, "a": [1, 2]}) == canonical_json({"a": [1, 2], "b": 1})
    assert content_hash({"b": 1, "a": 2}) == content_hash({"a": 2, "b": 1})


def test_canonical_json_rejects_nan():
    with pytest.raises(ValueError):
        canonical_json({"x": float("nan")})


def test_derive_seed_is_stable():
    assert derive_seed(42, "planner", 0) == derive_seed(42, "planner", 0)
    assert derive_seed(42, "planner", 0) != derive_seed(42, "planner", 1)


def test_task_rejects_unknown_fields_and_bad_ids(task):
    data = task.model_dump()
    with pytest.raises(ValidationError):
        Task.model_validate({**data, "answer": "4"})  # hidden data cannot ride along
    with pytest.raises(ValidationError):
        Task.model_validate({**data, "task_id": "HumanEval/0"})


def test_message_roundtrip_and_hash_check():
    m = _plan_msg()
    again = Message.model_validate(json.loads(canonical_json(m)))
    assert again == m and again.content_hash == m.content_hash
    tampered = json.loads(canonical_json(m))
    tampered["content"]["facts"] = ["a", "CHANGED"]
    with pytest.raises(ValidationError, match="content_hash"):
        Message.model_validate(tampered)


def test_message_is_immutable():
    m = _plan_msg()
    with pytest.raises(ValidationError):
        m.content = PlanContent()  # type: ignore[misc]
    with pytest.raises(ValidationError):
        m.content.facts = ()  # type: ignore[misc]
    assert isinstance(m.content.facts, tuple)  # no mutable containers inside


def test_message_type_must_match_content():
    c = CandidateContent(answer="4")
    with pytest.raises(ValidationError):
        Message(
            message_id="m",
            run_id="r",
            sender="executor",
            receiver="verifier",
            message_type="plan",
            sequence=0,
            content=c,
            content_hash=content_hash(c),
        )


def test_derive_creates_new_linked_message():
    m = _plan_msg()
    d = m.derive(PlanContent(facts=("a",)), message_id="run_b.m000x", run_id="run_b")
    assert d.parent_message_ids == (m.message_id,)
    assert d.content_hash != m.content_hash
    assert m.content.facts == ("a", "b")  # original untouched
    with pytest.raises(ValueError):
        m.derive(CandidateContent(answer="x"), message_id="z", run_id="run_b")


def test_verdict_revise_requires_answer():
    with pytest.raises(ValidationError):
        VerdictContent(decision="revise")
    assert VerdictContent(decision="revise", answer="5").answer == "5"


def test_usage_sources_are_consistent():
    with pytest.raises(ValidationError):
        Usage(source="unavailable", input_tokens=3, output_tokens=1)
    with pytest.raises(ValidationError):
        Usage(source="server_reported", input_tokens=3)
    t = UsageTotals()
    t = t.add(Usage(source="server_reported", input_tokens=10, output_tokens=2))
    t = t.add(Usage(source="estimated", input_tokens=5, output_tokens=1))
    t = t.add(Usage(source="unavailable"))
    assert (t.server_reported_input, t.estimated_input, t.unavailable_calls) == (10, 5, 1)


def test_fault_spec_and_injection_result():
    FaultSpec.model_validate(
        {
            "id": "factual_corruption_001",
            "type": "factual_corruption",
            "location": "planner_to_executor",
            "severity": "S1",
            "seed": 42,
            "target_field": "facts",
        }
    )
    with pytest.raises(ValidationError):
        InjectionResult(
            fault_id="f",
            attempted=True,
            applicable=False,
            applied=True,
            structurally_valid=True,
            semantically_valid=True,
            original_hash="h",
            mutated_hash="h2",
            validation_reason="x",
        )
    with pytest.raises(ValidationError):
        InjectionResult(
            fault_id="f",
            attempted=True,
            applicable=True,
            applied=True,
            structurally_valid=True,
            semantically_valid=True,
            original_hash="h",
            mutated_hash=None,
            validation_reason="x",
        )
