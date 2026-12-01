import pytest

from multiagentfailbench.agents.base import ParseFailure, default_agents
from multiagentfailbench.models.client import ChatMessage, make_request_id, parse_request_id
from multiagentfailbench.models.errors import ModelError
from multiagentfailbench.models.mock_client import MockClient, MockFailure, MockScript
from multiagentfailbench.orchestration.termination import BudgetTracker, Limits, Terminate
from multiagentfailbench.schemas import CandidateContent, Message, PlanContent

MSGS = [ChatMessage(role="user", content="x")]


async def test_mock_is_deterministic_and_input_sensitive(sampling):
    c = MockClient()
    rid = make_request_id("run_a", "t1", "planner", 0)
    a = await c.generate(MSGS, sampling, rid)
    b = await c.generate(MSGS, sampling, rid)
    other = await c.generate([ChatMessage(role="user", content="y")], sampling, rid)
    assert a.text == b.text and a.text != other.text
    assert a.usage.source == "estimated"


async def test_mock_scripted_failures(sampling):
    c = MockClient(
        MockScript(
            failures=(
                MockFailure(role="executor", kind="http_5xx"),
                MockFailure(role="planner", kind="malformed_json"),
            )
        )
    )
    with pytest.raises(ModelError) as ei:
        await c.generate(MSGS, sampling, make_request_id("r", "t", "executor", 1))
    assert ei.value.kind == "http_5xx"
    r = await c.generate(MSGS, sampling, make_request_id("r", "t", "planner", 0))
    assert isinstance(default_agents()["planner"].parse(r.text), ParseFailure)


def test_request_id_roundtrip_and_validation():
    assert parse_request_id(make_request_id("r", "t", "verifier", 2)).position == 2
    with pytest.raises(ValueError):
        make_request_id("r", "a/b", "planner", 0)


def test_parse_accepts_fenced_json_and_rejects_extra_keys():
    ex = default_agents()["executor"]
    ok = ex.parse('```json\n{"answer": "4", "reasoning": "r"}\n```')
    assert isinstance(ok, CandidateContent) and ok.answer == "4"
    assert isinstance(ex.parse('Sure! {"answer": "4"} done'), CandidateContent)
    bad = ex.parse('{"answer": "4", "confidence": 0.9}')
    assert isinstance(bad, ParseFailure) and bad.reason == "schema_violation"
    assert ex.parse("no json here").reason == "no_json_object"


def test_context_visibility_follows_policy(task):
    agents = default_agents()
    plan = Message.create(
        message_id="r.m000",
        run_id="r",
        sender="planner",
        receiver="executor",
        sequence=0,
        content=PlanContent(facts=("PLANFACT",)),
    )
    cand = Message.create(
        message_id="r.m001",
        run_id="r",
        sender="executor",
        receiver="verifier",
        sequence=1,
        content=CandidateContent(answer="CANDANS"),
    )
    verifier_ctx = " ".join(m.content for m in agents["verifier"].build_context(task, [plan, cand]))
    assert "CANDANS" in verifier_ctx and "PLANFACT" not in verifier_ctx
    executor_ctx = " ".join(m.content for m in agents["executor"].build_context(task, [plan]))
    assert "PLANFACT" in executor_ctx and task.input in executor_ctx
    # message metadata never reaches agents
    assert plan.message_id not in executor_ctx and plan.content_hash not in executor_ctx


def test_budget_tracker_limits():
    now = [0.0]
    t = BudgetTracker(Limits(max_agent_calls=2, max_duration_s=10), clock=lambda: now[0])
    t.before_agent_call()
    t.before_agent_call()
    with pytest.raises(Terminate) as ei:
        t.before_agent_call()
    assert ei.value.reason == "max_steps"

    t2 = BudgetTracker(Limits(max_agent_calls=5, max_duration_s=10), clock=lambda: now[0])
    now[0] = 11.0
    with pytest.raises(Terminate) as ei:
        t2.before_agent_call()
    assert ei.value.reason == "timeout"

    t3 = BudgetTracker(Limits(max_agent_calls=5, max_duration_s=10))
    with pytest.raises(Terminate) as ei:
        t3.before_recovery()  # default max_recovery_attempts = 0
    assert ei.value.reason == "budget_exhausted"
