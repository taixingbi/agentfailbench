"""Counterfactual replay hook: identity replay reproduces downstream; a transform changes it."""

from multiagentfailbench.schemas import PlanContent
from multiagentfailbench.tracing.reader import read_trace

from ..conftest import chain, make_ctx


async def _source(task, sampling, limits, tmp_path):
    wf = chain("planner", "executor", "verifier")
    ctx = make_ctx(task, sampling, limits, run_id="run_source")
    await wf.run(ctx)
    ctx.recorder.commit(tmp_path / "source.jsonl")
    return wf, read_trace(tmp_path / "source.jsonl")


async def test_identity_replay_reproduces_downstream(task, sampling, limits, tmp_path):
    wf, src = await _source(task, sampling, limits, tmp_path)
    plan = src.messages()[0]
    ctx = make_ctx(task, sampling, limits, run_id="run_replay")
    out = await wf.resume_from(ctx, src, plan.message_id)
    assert out.agent_calls == 2  # only executor + verifier re-ran
    orig = [m.content for m in src.messages()]
    assert [m.content for m in out.messages] == orig
    assert out.messages[0] is plan or out.messages[0] == plan  # upstream verbatim
    ctx.recorder.commit(tmp_path / "replay.jsonl")
    rt = read_trace(tmp_path / "replay.jsonl")
    assert rt.of_type("run_start")[0].payload["replay_of"] == "run_source"
    assert not rt.of_type("fault_injected")


async def test_transformed_replay_records_change_and_preserves_original(
    task, sampling, limits, tmp_path
):
    wf, src = await _source(task, sampling, limits, tmp_path)
    plan = src.messages()[0]

    def drop_facts(m):
        return PlanContent(subtasks=m.content.subtasks, assumptions=m.content.assumptions, facts=())

    ctx = make_ctx(task, sampling, limits, run_id="run_branch")
    out = await wf.resume_from(ctx, src, plan.message_id, drop_facts, "test_drop_facts")

    delivered = out.messages[0]
    assert delivered.parent_message_ids == (plan.message_id,)
    assert delivered.content.facts == () and plan.content.facts != ()  # original intact
    # downstream saw a different input, so (deterministic mock) its output differs
    assert out.messages[1].content != src.messages()[1].content
    ctx.recorder.commit(tmp_path / "branch.jsonl")
    fi = read_trace(tmp_path / "branch.jsonl").of_type("fault_injected")
    assert len(fi) == 1 and fi[0].payload["content_changed"] is True
    assert fi[0].payload["original_hash"] == plan.content_hash


async def test_replay_from_executor_edge(task, sampling, limits, tmp_path):
    wf, src = await _source(task, sampling, limits, tmp_path)
    cand = src.messages()[1]
    ctx = make_ctx(task, sampling, limits, run_id="run_l2")
    out = await wf.resume_from(ctx, src, cand.message_id)
    assert out.agent_calls == 1
    # upstream (plan + candidate) identical to the source run
    assert [m.content_hash for m in out.messages[:2]] == [
        m.content_hash for m in src.messages()[:2]
    ]
