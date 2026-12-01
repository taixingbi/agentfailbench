import pytest

from multiagentfailbench.models.mock_client import MockClient, MockFailure, MockScript
from multiagentfailbench.orchestration.termination import Limits
from multiagentfailbench.tracing.reader import Trace, read_trace

from ..conftest import chain, make_ctx


async def test_b3_chain_end_to_end_records_everything(task, sampling, limits, tmp_path):
    ctx = make_ctx(task, sampling, limits)
    out = await chain("planner", "executor", "verifier").run(ctx)
    assert out.termination_reason == "completed" and out.final_answer == "4"
    assert out.agent_calls == 3
    assert [m.message_type for m in out.messages] == ["plan", "candidate", "verdict"]
    assert [(m.sender, m.receiver) for m in out.messages] == [
        ("planner", "executor"),
        ("executor", "verifier"),
        ("verifier", "orchestrator"),
    ]
    assert out.messages[1].parent_message_ids == (out.messages[0].message_id,)

    path = tmp_path / "t.jsonl"
    ctx.recorder.commit(path)
    tr = read_trace(path)
    assert [m.content_hash for m in tr.messages()] == [m.content_hash for m in out.messages]
    assert len(tr.of_type("agent_invocation")) == 3 == len(tr.of_type("model_response"))
    assert tr.termination().payload["reason"] == "completed"
    # each agent call got a distinct, deterministic seed derived from the run seed
    seeds = [e.payload["sampling"]["seed"] for e in tr.of_type("agent_invocation")]
    assert len(set(seeds)) == 3 and 42 not in seeds


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (MockFailure(role="executor", kind="http_5xx"), "model_failure"),
        (MockFailure(role="executor", kind="connection"), "model_failure"),
        (MockFailure(role="executor", kind="timeout"), "timeout"),
        (MockFailure(role="planner", kind="malformed_json"), "invalid_output"),
        (MockFailure(role="executor", kind="truncated"), "invalid_output"),
        (MockFailure(role="verifier", kind="invalid_schema"), "invalid_output"),
    ],
)
async def test_failures_get_explicit_terminal_states(task, sampling, limits, failure, reason):
    client = MockClient(MockScript(answers={task.task_id: "4"}, failures=(failure,)))
    ctx = make_ctx(task, sampling, limits, client=client)
    out = await chain("planner", "executor", "verifier").run(ctx)
    assert out.termination_reason == reason
    assert out.final_answer is None  # a failure never becomes an answer
    terms = Trace(tuple(ctx.recorder.events)).of_type("termination")
    assert len(terms) == 1 and terms[0].payload["reason"] == reason


async def test_verifier_reject(task, sampling, limits):
    client = MockClient(MockScript(answers={task.task_id: "4"}, verifier_decision="reject"))
    out = await chain("planner", "executor", "verifier").run(
        make_ctx(task, sampling, limits, client=client)
    )
    assert out.termination_reason == "rejected" and out.final_answer is None


async def test_call_limit_enforced(task, sampling):
    out = await chain("planner", "executor", "verifier").run(
        make_ctx(task, sampling, Limits(max_agent_calls=2, max_duration_s=30))
    )
    assert out.termination_reason == "max_steps" and out.agent_calls == 2


async def test_run_deadline_enforced(task, sampling):
    client = MockClient(MockScript(delay_s=0.5))
    out = await chain("planner", "executor").run(
        make_ctx(task, sampling, Limits(max_agent_calls=5, max_duration_s=0.2), client=client)
    )
    assert out.termination_reason == "timeout"


async def test_unexpected_exception_is_infrastructure_error(task, sampling, limits):
    class Broken(MockClient):
        async def generate(self, *a, **k):
            raise RuntimeError("bug")

    ctx = make_ctx(task, sampling, limits, client=Broken())
    out = await chain("single").run(ctx)
    assert out.termination_reason == "infrastructure_error"
    assert ctx.recorder.events[-1].event_type == "termination"


async def test_trace_commit_never_overwrites(task, sampling, limits, tmp_path):
    ctx = make_ctx(task, sampling, limits)
    await chain("single").run(ctx)
    ctx.recorder.commit(tmp_path / "t.jsonl")
    with pytest.raises(FileExistsError):
        ctx.recorder.commit(tmp_path / "t.jsonl")


def test_tampered_trace_is_rejected(task, sampling, limits, tmp_path):
    import asyncio

    ctx = make_ctx(task, sampling, limits)
    asyncio.run(chain("planner", "executor").run(ctx))
    path = tmp_path / "t.jsonl"
    ctx.recorder.commit(path)
    lines = path.read_text().splitlines(keepends=True)
    i = next(i for i, ln in enumerate(lines) if '"event_type":"message_created"' in ln)
    lines[i] = lines[i].replace("mock-fact-", "evil-fact-")
    text = "".join(lines)
    bad = tmp_path / "bad.jsonl"
    bad.write_text(text)
    with pytest.raises(Exception, match=r"event_hash|content_hash"):
        read_trace(bad)
