"""Research-validity invariants: no reference leakage and no injection-metadata leakage."""

import ast
from pathlib import Path

import yaml

from multiagentfailbench.config import load_experiment
from multiagentfailbench.experiments import runner
from multiagentfailbench.models.mock_client import MockClient
from multiagentfailbench.schemas import PlanContent
from multiagentfailbench.tracing.reader import read_trace

from ..conftest import CANARIES, REPO, SMOKE_CONFIG, chain, make_ctx

PKG = REPO / "src/multiagentfailbench"
AGENT_SIDE = ("agents", "orchestration", "models", "schemas", "tracing", "injection")
FORBIDDEN_FOR_AGENT_SIDE = ("evaluators", "experiments", "datasets", "observational")


def test_agent_side_code_never_imports_evaluators():
    for sub in AGENT_SIDE:
        for py in (PKG / sub).rglob("*.py"):
            tree = ast.parse(py.read_text())
            for node in ast.walk(tree):
                mods = []
                if isinstance(node, ast.Import):
                    mods = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    mods = [node.module]
                for m in mods:
                    for bad in FORBIDDEN_FOR_AGENT_SIDE:
                        assert f"multiagentfailbench.{bad}" not in m, f"{py} imports {m}"


async def test_no_reference_data_reaches_any_model_request(tmp_path, monkeypatch):
    data = yaml.safe_load(SMOKE_CONFIG.read_text())
    data["output_root"] = str(tmp_path / "out")
    p = tmp_path / "smoke.yaml"
    p.write_text(yaml.safe_dump(data))
    exp = load_experiment(p)

    clients: list[MockClient] = []

    def factory(model):
        c = runner.build_client(model)
        clients.append(c)
        return c

    await runner.run_experiment(exp, client_factory=factory)
    sent = "\n".join(m.content for _, msgs in clients[0].requests for m in msgs)
    assert sent, "no requests captured"
    for canary in CANARIES:
        assert canary not in sent
    assert "ref_fixture_" not in sent  # not even reference IDs
    # and the persisted agent contexts agree
    for tp in (exp.namespace_dir / "traces").glob("*.jsonl"):
        for ev in read_trace(tp).of_type("agent_invocation"):
            ctx_text = " ".join(m["content"] for m in ev.payload["context"])
            assert not any(c in ctx_text for c in CANARIES)


async def test_injection_metadata_never_reaches_downstream_agents(task, sampling, limits, tmp_path):
    wf = chain("planner", "executor", "verifier")
    src_ctx = make_ctx(task, sampling, limits, run_id="run_src")
    await wf.run(src_ctx)
    src_ctx.recorder.commit(tmp_path / "s.jsonl")
    src = read_trace(tmp_path / "s.jsonl")

    client = MockClient()
    ctx = make_ctx(task, sampling, limits, client=client, run_id="run_inj")
    await wf.resume_from(
        ctx,
        src,
        src.messages()[0].message_id,
        lambda m: PlanContent(facts=("SUBSTITUTED",)),
        "factual_corruption_test",
    )
    sent = "\n".join(m.content for _, msgs in client.requests for m in msgs)
    assert "SUBSTITUTED" in sent  # the mutation itself is delivered...
    for leak in (
        "factual_corruption",
        "fault",
        "inject",
        "original_hash",
        "run_src",
        src.messages()[0].message_id,
    ):
        assert leak not in sent  # ...but nothing that labels it as injected


async def test_paired_branches_share_identical_upstream(task, sampling, limits, tmp_path):
    wf = chain("planner", "executor", "verifier")
    src_ctx = make_ctx(task, sampling, limits, run_id="run_src")
    await wf.run(src_ctx)
    src_ctx.recorder.commit(tmp_path / "s.jsonl")
    src = read_trace(tmp_path / "s.jsonl")
    cand_id = src.messages()[1].message_id

    clean = await wf.resume_from(make_ctx(task, sampling, limits, run_id="run_c"), src, cand_id)
    other = await wf.resume_from(make_ctx(task, sampling, limits, run_id="run_d"), src, cand_id)
    assert (
        [m.content_hash for m in clean.messages[:2]]
        == [m.content_hash for m in other.messages[:2]]
        == [m.content_hash for m in src.messages()[:2]]
    )


def test_reference_file_is_separate_from_task_file():
    tasks_text = Path("tests/fixtures/smoke/tasks.jsonl").read_text()
    for canary in CANARIES:
        assert canary not in tasks_text
    assert '"answer"' not in tasks_text
