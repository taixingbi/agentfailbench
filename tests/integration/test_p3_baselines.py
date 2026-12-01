"""P3-B02..B05: verifier reject policy, self-consistency (B1), evaluator infra errors, sandbox
concurrency cap, identity replay and E0 metrics. All offline (mock / fake clients)."""

import asyncio
import json
from fractions import Fraction
from pathlib import Path

import pyarrow.parquet as pq
import pytest
import yaml

from multiagentfailbench.agents.base import default_agents
from multiagentfailbench.config import ConfigError, load_experiment
from multiagentfailbench.evaluators.answer_keys import code_key, hotpot_key, numeric_key
from multiagentfailbench.evaluators.sandbox import SandboxUnavailable
from multiagentfailbench.experiments import runner
from multiagentfailbench.experiments.audit import audit_namespace
from multiagentfailbench.experiments.metrics import (
    cluster_bootstrap_ci,
    compute_metrics,
    qualified_subset,
)
from multiagentfailbench.experiments.replay import parse_edge, replay_set_dir, run_replays
from multiagentfailbench.experiments.runner import (
    ExperimentError,
    Scorer,
    effective_results,
    load_status,
    reevaluate,
    run_experiment,
)
from multiagentfailbench.models.client import ModelResponse, parse_request_id
from multiagentfailbench.models.mock_client import MockClient, MockFailure, MockScript
from multiagentfailbench.orchestration import SelfConsistencyWorkflow
from multiagentfailbench.schemas.result import EvaluationResult, RunResult, Usage, UsageTotals
from multiagentfailbench.schemas.task import Task
from multiagentfailbench.tracing.reader import read_trace

from ..conftest import CANARIES, REPO, SMOKE_CONFIG, chain, make_ctx

SMOKE_P3 = REPO / "configs/experiments/smoke_p3.yaml"
B3 = "b3_planner_executor_verifier"


def _load(tmp_path: Path, src: Path = SMOKE_P3, **overrides):
    data = yaml.safe_load(src.read_text())
    data["output_root"] = str(tmp_path / "out")
    data.update(overrides)
    p = tmp_path / f"{data['name']}.yaml"
    p.write_text(yaml.safe_dump(data))
    return load_experiment(p)


class PositionClient:
    """Fake model whose single-agent answer depends on the call position (sample index)."""

    model_id = "fake-position-v0"

    def __init__(self, texts: list[str]):
        self.texts = texts
        self.seeds: list[int | None] = []

    async def aclose(self) -> None:
        return None

    async def generate(self, messages, sampling, request_id):
        key = parse_request_id(request_id)
        self.seeds.append(sampling.seed)
        return ModelResponse(
            request_id=request_id,
            model_id=self.model_id,
            text=self.texts[key.position],
            finish_reason="stop",
            usage=Usage(input_tokens=1, output_tokens=1, source="estimated"),
            latency_ms=0.0,
            transport_attempts=1,
            raw={},
        )


def _cand(ans: str) -> str:
    return json.dumps({"answer": ans, "reasoning": "r", "intermediate": []})


def _sc(k: int) -> SelfConsistencyWorkflow:
    return SelfConsistencyWorkflow(default_agents()["single"], k)


# ------------------------------------------------------------------ config and hashing


def test_existing_smoke_config_hash_is_unchanged():
    # New optional fields must not move existing namespaces. 4a8be566086c is the P1 smoke
    # namespace on disk (created without --backend); 3902c6f1a4d5 is the `make smoke` variant.
    assert load_experiment(SMOKE_CONFIG).config_hash.startswith("sha256:4a8be566086c")
    exp = load_experiment(SMOKE_CONFIG, backend_override="mock")
    assert exp.config_hash.startswith("sha256:3902c6f1a4d5")


@pytest.mark.parametrize(
    ("cond", "msg"),
    [
        ({"id": "x", "workflow": "self_consistency", "agents": ["single"]}, "samples"),
        ({"id": "x", "agents": ["single"], "samples": 3}, "only valid"),
        (
            {
                "id": "x",
                "agents": ["planner", "executor"],
                "verifier_reject_policy": "fallback_candidate",
            },
            "verifier",
        ),
        (
            {"id": "x", "workflow": "self_consistency", "agents": ["single"], "samples": 9},
            "max_agent_calls",
        ),
    ],
)
def test_invalid_conditions_are_rejected(tmp_path, cond, msg):
    with pytest.raises(ConfigError, match=msg):
        _load(tmp_path, conditions=[cond])


def test_non_default_policy_changes_hash(tmp_path):
    a = _load(tmp_path, conditions=[{"id": "x", "agents": ["planner", "executor", "verifier"]}])
    b = _load(
        tmp_path,
        conditions=[
            {
                "id": "x",
                "agents": ["planner", "executor", "verifier"],
                "verifier_reject_policy": "fallback_candidate",
            }
        ],
    )
    assert a.config_hash != b.config_hash


# ------------------------------------------------------------------ B02 verifier reject policy


@pytest.mark.parametrize(
    ("policy", "reason", "final"),
    [("no_answer", "rejected", None), ("fallback_candidate", "completed", "4")],
)
async def test_reject_policy(task, sampling, limits, policy, reason, final):
    wf = chain("planner", "executor", "verifier")
    wf = type(wf)(wf.agents, reject_policy=policy)
    client = MockClient(MockScript(answers={task.task_id: "4"}, verifier_decision="reject"))
    out = await wf.run(make_ctx(task, sampling, limits, client))
    assert (out.termination_reason, out.final_answer) == (reason, final)
    assert out.verifier_decision == "reject" and out.candidate_answer == "4"


async def test_false_rejection_is_measurable_end_to_end(tmp_path, monkeypatch):
    exp = _load(tmp_path, conditions=[{"id": "b3", "agents": ["planner", "executor", "verifier"]}])
    script = exp.model.mock.model_copy(update={"verifier_decision": "reject"})

    def factory(model):
        return MockClient(script)

    await run_experiment(exp, client_factory=factory)
    status = load_status(exp.namespace_dir)
    assert {r.termination_reason for r in status} == {"rejected"}
    assert all(r.evaluation and not r.evaluation.success for r in status)
    # fixture_000001 ("4") and fixture_000003 ("Paris") candidates are correct -> false rejects
    correct = {r.task_id for r in status if r.candidate_evaluation.success}
    assert correct == {"fixture_000001", "fixture_000003"}
    v = compute_metrics(exp, write=False)["groups"]["all/b3"]["verifier"]
    assert v["false_rejection"] == {"count": 4, "of_scored_rejects": 6}


# ------------------------------------------------------------------ B03 self-consistency


async def test_majority_vote_uses_answer_key(task, sampling, limits):
    client = PositionClient([_cand("5"), _cand("4.0"), _cand("4")])
    ctx = make_ctx(task, sampling, limits, client)
    ctx.answer_key = numeric_key
    out = await _sc(3).run(ctx)
    assert out.termination_reason == "completed"
    assert out.final_answer == "4.0"  # first raw answer carrying the winning key "4"
    assert out.agent_calls == 3
    agg = ctx.recorder.events[-2]
    assert agg.event_type == "aggregation" and agg.payload["counts"] == {"4": 2, "5": 1}


async def test_tie_goes_to_earliest_vote(task, sampling, limits):
    out = await _sc(2).run(
        make_ctx(task, sampling, limits, PositionClient([_cand("7"), _cand("4")]))
    )
    assert out.final_answer == "7"


async def test_parse_failures_cost_calls_but_cast_no_vote(task, sampling, limits):
    client = PositionClient(["not json", _cand("3"), "nope"])
    out = await _sc(3).run(make_ctx(task, sampling, limits, client))
    assert (out.final_answer, out.agent_calls) == ("3", 3)


async def test_all_samples_unparseable_is_invalid_output(task, sampling, limits):
    out = await _sc(2).run(make_ctx(task, sampling, limits, PositionClient(["x", "y"])))
    assert out.termination_reason == "invalid_output" and out.final_answer is None


async def test_no_keyable_answer_returns_first_parsed_unvoted(task, sampling, limits):
    ctx = make_ctx(task, sampling, limits, PositionClient([_cand("many"), _cand("lots")]))
    ctx.answer_key = numeric_key
    out = await _sc(2).run(ctx)
    assert out.final_answer == "many" and "unvoted" in out.termination_detail


async def test_sample_zero_is_seed_matched_to_b0(task, sampling, limits):
    sc_client = PositionClient([_cand("1")] * 3)
    await _sc(3).run(make_ctx(task, sampling, limits, sc_client))
    b0_client = PositionClient([_cand("1")])
    await chain("single").run(make_ctx(task, sampling, limits, b0_client))
    assert sc_client.seeds[0] == b0_client.seeds[0]
    assert len(set(sc_client.seeds)) == 3


def test_answer_keys_are_reference_free_normalizers():
    assert numeric_key("The answer is 1,000") == numeric_key("1000.0") == "1000"
    assert numeric_key("2 or 3") is None
    assert hotpot_key("The Beatles.") == hotpot_key("beatles")
    assert code_key("```python\ndef f():\n    return 1   \n\n```") == "def f():\n    return 1"


async def test_self_consistency_requests_carry_no_reference_data(tmp_path):
    exp = _load(
        tmp_path,
        conditions=[
            {"id": "b1", "workflow": "self_consistency", "agents": ["single"], "samples": 3}
        ],
    )
    clients = []

    def factory(model):
        c = runner.build_client(model)
        clients.append(c)
        return c

    await run_experiment(exp, client_factory=factory)
    sent = "\n".join(m.content for _, msgs in clients[0].requests for m in msgs)
    assert sent and not any(c in sent for c in CANARIES)


# ------------------------------------------------------------------ B02 evaluator infra errors


async def test_sandbox_outage_is_recorded_unscored_and_reevaluable(tmp_path, monkeypatch):
    exp = _load(tmp_path, conditions=[{"id": "b0", "agents": ["single"]}])
    real = runner.evaluate

    def down(task, answer, store):
        if task.task_id == "fixture_000002":
            raise SandboxUnavailable("docker daemon not reachable")
        return real(task, answer, store)

    monkeypatch.setattr(runner, "evaluate", down)
    s = await run_experiment(exp)
    assert s.remaining == 0  # the session completes; nothing is silently dropped
    bad = [r for r in load_status(exp.namespace_dir) if r.evaluation_error]
    assert len(bad) == 2 and all(r.evaluation is None for r in bad)
    for r in bad:
        ev = read_trace(exp.namespace_dir / "traces" / f"{r.run_id}.jsonl").of_type("evaluation")
        assert (
            ev[0].payload["evaluation"] is None
            and "SandboxUnavailable" in ev[0].payload["evaluation_error"]
        )
    report = audit_namespace(exp)
    assert report["ok"] and report["unscored_runs"] == 2
    g = compute_metrics(exp, write=False)["groups"]["all/b0"]
    assert (g["scored"], g["unscored_infra"]) == (4, 2)

    # still down: nothing is written
    assert (await reevaluate(exp))["still_failing"] == 2
    assert not (exp.namespace_dir / "evaluations.jsonl").exists()

    monkeypatch.setattr(runner, "evaluate", real)
    traces_before = {p.name: p.read_bytes() for p in (exp.namespace_dir / "traces").iterdir()}
    assert (await reevaluate(exp))["rescored"] == 2
    assert {
        p.name: p.read_bytes() for p in (exp.namespace_dir / "traces").iterdir()
    } == traces_before
    eff = effective_results(exp.namespace_dir)
    assert all(r.evaluation is not None and not r.evaluation_error for r in eff)
    assert (await reevaluate(exp))["rescored"] == 0  # idempotent
    assert audit_namespace(exp)["unscored_runs"] == 0
    assert compute_metrics(exp, write=False)["groups"]["all/b0"]["scored"] == 6


async def test_scorer_caps_concurrent_sandbox_runs(monkeypatch):
    live = {"now": 0, "max": 0}

    def slow(task, answer, store):
        live["now"] += 1
        live["max"] = max(live["max"], live["now"])
        import time

        time.sleep(0.05)
        live["now"] -= 1
        return EvaluationResult(evaluator="humaneval_exec", evaluator_version="t", success=True)

    monkeypatch.setattr(runner, "evaluate", slow)
    scorer = Scorer(store=None, sandbox_sem=asyncio.Semaphore(2))  # type: ignore[arg-type]
    t = Task(
        task_id="humaneval_test_000000",
        dataset="humaneval",
        dataset_revision="x",
        domain="code",
        split="test",
        input="def f(): ...",
        evaluator_type="humaneval_exec",
        reference_id="ref_humaneval_test_000000",
    )
    await asyncio.gather(*(scorer.score(t, "x") for _ in range(8)))
    assert live["max"] == 2


async def test_non_infrastructure_evaluator_errors_still_abort(tmp_path, monkeypatch):
    exp = _load(tmp_path, conditions=[{"id": "b0", "agents": ["single"]}])

    def broken(*a, **k):
        raise ValueError("evaluator bug")

    monkeypatch.setattr(runner, "evaluate", broken)
    with pytest.raises(ExperimentError, match="session aborted"):
        await run_experiment(exp)


# ------------------------------------------------------------------ B04 identity replay


async def test_identity_replay_reproduces_mock_runs_and_audits(tmp_path):
    exp = _load(tmp_path)
    await run_experiment(exp)
    s = await run_replays(exp, B3, ("planner", "executor"), replays_per_source=2)
    assert (s["planned"], s["executed"], s["skipped_sources"]) == (12, 12, 0)
    assert (await run_replays(exp, B3, ("planner", "executor"), replays_per_source=2))[
        "executed"
    ] == 0

    set_dir = replay_set_dir(exp, B3, ("planner", "executor"))
    main = {r.run_id: r for r in load_status(exp.namespace_dir)}
    replays = load_status(set_dir)
    for r in replays:
        src = main[r.replay_of]
        assert r.final_answer == src.final_answer and r.agent_calls == 2  # executor + verifier
        tr = read_trace(set_dir / "traces" / f"{r.run_id}.jsonl")
        assert tr.events[0].payload["replay_of"] == src.run_id
        src_tr = read_trace(exp.namespace_dir / "traces" / f"{src.run_id}.jsonl")
        seeds = lambda t: [e.payload["sampling"]["seed"] for e in t.of_type("agent_invocation")]  # noqa: E731
        assert seeds(tr) == seeds(src_tr)[1:]  # downstream seeds matched to the source

    report = audit_namespace(exp)
    assert report["ok"], report["errors"]
    agree = compute_metrics(exp)["replay_agreement"][set_dir.name]["all"]
    assert agree["success_agreement"] == 1.0 and agree["identical_final_answer"] == 1.0
    rows = pq.read_table(exp.namespace_dir / "evaluation_results.parquet").to_pylist()
    assert len(rows) == 30 + 12

    victim = next((set_dir / "traces").glob("*.jsonl"))
    victim.write_text(victim.read_text().replace('"replay_of"', '"replay_0f"', 1))
    assert not audit_namespace(exp)["ok"]


async def test_replay_requires_complete_source_and_valid_edge(tmp_path):
    exp = _load(tmp_path)
    await run_experiment(exp, limit=3)
    with pytest.raises(ExperimentError, match="not completed"):
        await run_replays(exp, B3, ("planner", "executor"))
    await run_experiment(exp)
    with pytest.raises(ExperimentError, match="not an edge"):
        await run_replays(exp, B3, ("planner", "verifier"))
    with pytest.raises(ExperimentError, match="not a chain"):
        await run_replays(exp, "b1_single_sc3", ("planner", "executor"))
    assert parse_edge("executor->verifier") == ("executor", "verifier")
    with pytest.raises(ValueError):
        parse_edge("planner")


async def test_replay_skips_sources_that_never_reached_the_edge(tmp_path):
    exp = _load(tmp_path)
    fail = MockFailure(role="planner", kind="malformed_json", task_id="fixture_000002")
    script = exp.model.mock.model_copy(update={"failures": (fail,)})
    await run_experiment(exp, client_factory=lambda m: MockClient(script))
    s = await run_replays(
        exp, B3, ("planner", "executor"), client_factory=lambda m: MockClient(script)
    )
    assert (s["planned"], s["skipped_sources"]) == (4, 2)


# ------------------------------------------------------------------ B05 metrics


def _rr(task: str, cond: str, rep: int, ok: bool | None, **kw) -> RunResult:
    ev = None if ok is None else EvaluationResult(evaluator="e", evaluator_version="1", success=ok)
    base = dict(
        run_id=f"run_{task}_{cond}_{rep}",
        task_id=task,
        condition_id=cond,
        repetition=rep,
        config_hash="sha256:x",
        termination_reason="completed",
        final_answer="a",
        agent_calls=3,
        usage=UsageTotals(),
        latency_ms=1.0,
        evaluation=ev,
        evaluation_error=None if ok is not None else "SandboxUnavailable: x",
    )
    base.update(kw)
    return RunResult(**base)


def test_cluster_bootstrap_is_deterministic_and_bounded():
    per_task = {"a": [True, True], "b": [False, False], "c": [True, False]}
    ci1 = cluster_bootstrap_ci(per_task, seed=1)
    assert ci1 == cluster_bootstrap_ci(per_task, seed=1)
    assert 0.0 <= ci1[0] <= 0.5 <= ci1[1] <= 1.0
    assert cluster_bootstrap_ci({"a": [True] * 3}, seed=1) == (1.0, 1.0)
    assert cluster_bootstrap_ci({}, seed=1) is None


def test_qualified_subset_rules():
    runs = [
        *(_rr("t1", "b3", i, ok) for i, ok in enumerate([True, True, False])),  # 2/3 -> qualified
        *(_rr("t2", "b3", i, ok) for i, ok in enumerate([True, False, False])),  # 1/3 -> no
        *(
            _rr("t3", "b3", i, ok) for i, ok in enumerate([True, True, None])
        ),  # unscored -> undetermined
        *(_rr("t4", "b3", i, True) for i in range(2)),  # missing rep -> undetermined
        _rr("t2", "b0", 0, True),  # other condition ignored
    ]
    q = qualified_subset(runs, "b3", 3, Fraction(2, 3))
    assert (q["qualified"], q["not_qualified"], q["undetermined"]) == (["t1"], ["t2"], ["t3", "t4"])


def test_false_acceptance_and_usage_sources_stay_separate():
    from multiagentfailbench.experiments.metrics import _group_metrics

    u_srv = UsageTotals(server_reported_input=10, server_reported_output=5, server_reported_calls=1)
    u_est = UsageTotals(estimated_input=7, estimated_output=3, estimated_calls=1)
    runs = [
        _rr("t1", "b3", 0, False, verifier_decision="accept", usage=u_srv),  # false accept
        _rr("t2", "b3", 0, True, verifier_decision="accept", usage=u_est),
        _rr("t3", "b3", 0, None, verifier_decision="accept"),  # unscored: not in denominator
    ]
    m = _group_metrics(runs, seed=0)
    assert m["verifier"]["false_acceptance"] == {"count": 1, "of_scored_accepts": 2}
    assert (m["scored"], m["unscored_infra"], m["tsr"]) == (2, 1, 0.5)
    assert m["usage"]["server_reported"]["input_tokens"] == 10
    assert m["usage"]["estimated"]["input_tokens"] == 7
