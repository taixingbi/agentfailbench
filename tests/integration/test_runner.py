import json
from pathlib import Path

import pytest
import yaml

from multiagentfailbench.config import load_experiment
from multiagentfailbench.experiments.audit import audit_namespace
from multiagentfailbench.experiments.manifest import dry_run_summary, plan_runs
from multiagentfailbench.experiments.runner import (
    ExperimentError,
    build_client,
    load_status,
    run_experiment,
)

from ..conftest import SMOKE_CONFIG


@pytest.fixture
def exp(tmp_path):
    data = yaml.safe_load(SMOKE_CONFIG.read_text())
    data["output_root"] = str(tmp_path / "out")
    p = tmp_path / "smoke.yaml"
    p.write_text(yaml.safe_dump(data))
    return load_experiment(p)


async def test_full_run_is_complete_and_audits_clean(exp):
    s = await run_experiment(exp)
    assert (s.planned, s.executed, s.remaining) == (18, 18, 0)
    status = load_status(exp.namespace_dir)
    assert len({r.run_id for r in status}) == 18
    assert all(r.termination_reason for r in status)
    by_task = {r.task_id: r.evaluation.success for r in status if r.condition_id == "b0_single"}
    assert by_task == {"fixture_000001": True, "fixture_000002": False, "fixture_000003": True}
    report = audit_namespace(exp)
    assert report["ok"] and report["complete"], report["errors"]


async def test_resume_skips_completed_and_finishes_rest(exp):
    s1 = await run_experiment(exp, limit=5)
    assert (s1.executed, s1.remaining) == (5, 13)
    first = {r.run_id for r in load_status(exp.namespace_dir)}
    s2 = await run_experiment(exp)
    assert (s2.already_completed, s2.executed, s2.remaining) == (5, 13, 0)
    s3 = await run_experiment(exp)
    assert s3.executed == 0  # nothing re-executed
    status = load_status(exp.namespace_dir)
    assert len(status) == 18 and first <= {r.run_id for r in status}
    assert audit_namespace(exp)["ok"]


async def test_interrupted_run_leaves_no_partial_trace(exp, monkeypatch):
    from multiagentfailbench.experiments import runner

    calls = {"n": 0}
    real = runner.evaluate

    def flaky(*a, **k):
        calls["n"] += 1
        if calls["n"] == 3:
            raise RuntimeError("simulated crash mid-session")
        return real(*a, **k)

    monkeypatch.setattr(runner, "evaluate", flaky)
    with pytest.raises(ExperimentError, match="session aborted"):
        await run_experiment(exp)
    assert not (exp.namespace_dir / ".lock").exists()  # lock released on crash
    traces = list((exp.namespace_dir / "traces").glob("*"))
    assert all(p.suffix == ".jsonl" for p in traces)  # no partial/tmp traces
    assert len(traces) < 18
    monkeypatch.setattr(runner, "evaluate", real)
    await run_experiment(exp)
    rep = audit_namespace(exp)
    assert rep["ok"] and rep["complete"], rep["errors"]


async def test_concurrent_session_is_blocked(exp):
    exp.namespace_dir.mkdir(parents=True)
    (exp.namespace_dir / ".lock").write_text("123")
    with pytest.raises(ExperimentError, match="lock"):
        await run_experiment(exp)


async def test_changed_manifest_is_refused(exp):
    await run_experiment(exp, limit=1)
    mpath = exp.namespace_dir / "run_manifest.json"
    m = json.loads(mpath.read_text())
    m["order_seed"] = 7
    mpath.write_text(json.dumps(m))
    with pytest.raises(ExperimentError, match="differs"):
        await run_experiment(exp)


def test_dry_run_never_builds_a_client(exp, monkeypatch):
    from multiagentfailbench.experiments import runner

    def boom(*a, **k):
        raise AssertionError("dry run touched the model client")

    monkeypatch.setattr(runner, "build_client", boom)
    s = dry_run_summary(exp)
    assert s["planned_runs"] == 18 and s["estimated_agent_calls_max"] == 36
    assert "ESTIMATE" in s["estimated_tokens"]["label"]
    assert not Path(s["output_dir"]).exists()


def test_manifest_is_deterministic_and_seeds_are_matched_across_conditions(exp):
    a, b = plan_runs(exp), plan_runs(exp)
    assert a == b
    cells: dict = {}
    for p in a.planned:
        cells.setdefault((p.task_id, p.repetition), set()).add(p.run_seed)
    assert all(len(s) == 1 for s in cells.values())  # matched across conditions
    assert len({next(iter(s)) for s in cells.values()}) == len(cells)  # distinct across cells


def test_openai_client_requires_env(exp, monkeypatch, tmp_path):
    from multiagentfailbench.config import load_model_config

    monkeypatch.delenv("AFB_QWEN_BASE_URL", raising=False)
    m = load_model_config(Path("configs/models/qwen2.5-7b-vllm.yaml"))
    with pytest.raises(ExperimentError, match="AFB_QWEN_BASE_URL"):
        build_client(m)
