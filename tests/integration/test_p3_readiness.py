"""O12-O14 readiness: draft guard, output policies, output-format report, prompt-dev split,
task subsets and the provisional E0 config. Offline (mock / fake clients); no endpoint."""

import json
from pathlib import Path

import pytest
import yaml

from multiagentfailbench.config import ConfigError, load_experiment
from multiagentfailbench.datasets.prepare import prompt_dev_split
from multiagentfailbench.experiments.manifest import dry_run_summary
from multiagentfailbench.experiments.metrics import compute_metrics
from multiagentfailbench.experiments.output_format import classify_call, output_format_report
from multiagentfailbench.experiments.replay import parse_edge, run_replays
from multiagentfailbench.experiments.runner import ExperimentError, load_status, run_experiment
from multiagentfailbench.models.client import ChatMessage, SamplingConfig
from multiagentfailbench.models.mock_client import MockClient, MockFailure
from multiagentfailbench.models.openai_compat import OpenAICompatClient

from ..conftest import REPO

SMOKE_P3 = REPO / "configs/experiments/smoke_p3.yaml"
E0_DRAFT = REPO / "configs/experiments/e0_pilot.draft.yaml"
DEV_DRAFT = REPO / "configs/experiments/p3_prompt_dev.draft.yaml"
SPLIT = REPO / "data/manifests/pilot_prompt_dev_split.json"
PILOT_MANIFEST = REPO / "data/manifests/pilot_manifest.json"
HAVE_PILOT = (REPO / "data/pilot/tasks.jsonl").is_file()


def _cfg(tmp_path: Path, src: Path = SMOKE_P3, **overrides) -> Path:
    data = yaml.safe_load(src.read_text())
    data["output_root"] = str(tmp_path / "out")
    data.update(overrides)
    p = tmp_path / f"{data['name']}.yaml"
    p.write_text(yaml.safe_dump(data))
    return p


class RecordingClient(MockClient):
    def __init__(self, script):
        super().__init__(script)
        self.samplings: list[SamplingConfig] = []

    async def generate(self, messages, sampling, request_id):
        self.samplings.append(sampling)
        return await super().generate(messages, sampling, request_id)


# --- config-hash stability ----------------------------------------------------------------


def test_existing_namespaces_keep_their_hashes():
    # P1 smoke (no flag) and the P3 smoke (mock) namespaces on disk.
    assert load_experiment(REPO / "configs/experiments/smoke.yaml").config_hash.startswith(
        "sha256:4a8be566086c"
    )
    assert load_experiment(SMOKE_P3, backend_override="mock").config_hash.startswith(
        "sha256:70c6016d6e1f"
    )


def test_new_fields_change_hash_only_when_set(tmp_path):
    base = load_experiment(_cfg(tmp_path)).config_hash
    assert load_experiment(_cfg(tmp_path, prompt_set="v0", draft=False)).config_hash == base
    for override in (
        {"prompt_set": "v1-draft.1"},
        {"output_policy": "server_json_schema"},
        {"draft": True},
        {"estimate": {"seconds_per_call": 5.0}},
    ):
        assert load_experiment(_cfg(tmp_path, **override)).config_hash != base, override


def test_v1_prompt_set_recorded_with_status(tmp_path):
    exp = load_experiment(_cfg(tmp_path, prompt_set="v1-draft.1"))
    assert exp.resolved["prompt_set"] == {"version": "v1-draft.1", "status": "unqualified"}
    assert exp.resolved["prompts"]["single"]["version"] == "single_v1-draft.1"


def test_config_rejects_unknown_prompt_set_and_manual_response_format(tmp_path):
    with pytest.raises(ConfigError, match="prompt_set"):
        load_experiment(_cfg(tmp_path, prompt_set="v9"))
    s = yaml.safe_load(SMOKE_P3.read_text())["sampling"]
    with pytest.raises(ConfigError, match="output_policy"):
        load_experiment(_cfg(tmp_path, sampling={**s, "response_format": {"type": "json_object"}}))


# --- draft guard (D-029) ------------------------------------------------------------------


async def test_draft_config_refuses_real_backend_before_any_side_effect(tmp_path):
    exp = load_experiment(_cfg(tmp_path, draft=True, model="configs/models/qwen2.5-7b-vllm.yaml"))
    assert exp.model.backend == "openai_compat"

    def factory(model):
        raise AssertionError("no client may be built for a draft config")

    with pytest.raises(ExperimentError, match="draft config is not authorized"):
        await run_experiment(exp, client_factory=factory)
    with pytest.raises(ExperimentError, match="draft config is not authorized"):
        await run_replays(
            exp, "b2_planner_executor", parse_edge("planner-executor"), client_factory=factory
        )
    assert not exp.namespace_dir.exists()
    assert dry_run_summary(exp)["real_model_execution_authorized"] is False


async def test_draft_config_runs_on_mock(tmp_path):
    exp = load_experiment(_cfg(tmp_path, draft=True, prompt_set="v1-draft.1"))
    await run_experiment(exp)
    assert {r.termination_reason for r in load_status(exp.namespace_dir)} <= {
        "completed",
        "rejected",
    }


# --- output policies (D-028) --------------------------------------------------------------


@pytest.mark.parametrize("policy", ["strict_json", "server_json_schema"])
async def test_output_policy_sets_response_format_uniformly(tmp_path, policy):
    exp = load_experiment(_cfg(tmp_path, prompt_set="v1-draft.1", output_policy=policy))
    client = RecordingClient(exp.model.mock)
    await run_experiment(exp, client_factory=lambda m: client)
    formats = [s.response_format for s in client.samplings]
    assert formats
    if policy == "strict_json":
        assert all(f is None for f in formats)
    else:
        assert all(f and f["type"] == "json_schema" for f in formats)
        names = {f["json_schema"]["name"] for f in formats}
        assert names == {"plan_output", "candidate_output", "verdict_output"}


def test_openai_body_carries_response_format_only_when_set():
    c = OpenAICompatClient(base_url="http://localhost:1", model_id="m")
    msgs = [ChatMessage(role="user", content="x")]
    s = SamplingConfig(temperature=0.0, max_tokens=8)
    assert "response_format" not in c._body(msgs, s)
    rf = {"type": "json_schema", "json_schema": {"name": "n", "schema": {}, "strict": True}}
    assert c._body(msgs, s.model_copy(update={"response_format": rf}))["response_format"] == rf


# --- output-format report -----------------------------------------------------------------


def test_classify_call_outcomes():
    from multiagentfailbench.agents.base import default_agents

    single = default_agents("v1-draft.1")["single"]
    assert classify_call(single, None) == "model_error"
    assert classify_call(single, "   \n") == "empty"
    assert classify_call(single, "The answer is 4") == "no_json_object"
    assert classify_call(single, '{"reasoning": "r"}') == "schema_violation"
    assert classify_call(single, '{"reasoning": "r", "intermediate": [], "answer": "4"}') == "ok"


async def test_output_format_report_counts_every_call(tmp_path):
    exp = load_experiment(_cfg(tmp_path, prompt_set="v1-draft.1"))
    failures = (
        MockFailure(role="verifier", kind="malformed_json"),
        MockFailure(role="single", kind="truncated"),
        MockFailure(role="executor", kind="empty_output"),
    )
    script = exp.model.mock.model_copy(update={"failures": failures})
    await run_experiment(exp, client_factory=lambda m: MockClient(script))
    rep = output_format_report(exp)
    calls = rep["groups"]["all"]["calls"]
    n_traces = len(list((exp.namespace_dir / "traces").glob("*.jsonl")))
    assert calls >= n_traces
    assert sum(rep["groups"]["all"]["counts"].values()) == calls
    g = rep["groups"]
    # B3 never reaches the verifier (the executor call fails); each call lands in one bucket.
    # The mock's empty_output is a server-side ModelError (no response), not empty text.
    assert g["role/executor"]["counts"]["model_error"] == g["role/executor"]["calls"] > 0
    assert g["role/single"]["truncation_rate"] == 1.0
    assert g["role/single"]["counts"]["ok"] == 0
    assert "role/verifier" not in g
    assert rep["groups"]["role/planner"]["invalid_output_rate"] == 0.0
    assert rep["repair"]["additional_calls"] == 0
    assert rep["decision_rule"]["exceeds_threshold"] is None  # mock is never evidence
    assert json.loads((exp.namespace_dir / "output_format.json").read_text()) == rep


# --- prompt-dev split (D-030) -------------------------------------------------------------


def test_prompt_dev_split_committed_reproducible_and_disjoint(tmp_path):
    (tmp_path / "pilot_manifest.json").write_bytes(PILOT_MANIFEST.read_bytes())
    regenerated = prompt_dev_split(manifest_dir=tmp_path)
    assert (tmp_path / "pilot_prompt_dev_split.json").read_bytes() == SPLIT.read_bytes()
    dev = set(regenerated["subsets"]["prompt_dev"])
    held = set(regenerated["subsets"]["heldout_qualification"])
    pilot = json.loads(PILOT_MANIFEST.read_text())
    pilot_ids = {i for d in pilot["datasets"].values() for i in d["task_ids"]}
    assert not dev & held and dev | held == pilot_ids
    assert len(dev) == 18 and len(held) == 42
    smoke = set(regenerated["subsets"]["real_smoke"])
    assert len(smoke) == 6 and smoke <= dev
    assert all(
        v == {"prompt_dev": 6, "heldout_qualification": 14}
        for v in regenerated["per_dataset"].values()
    )
    main = json.loads((REPO / "data/manifests/main_candidate_manifest.json").read_text())
    main_ids = {i for d in main["datasets"].values() for i in d["task_ids"]}
    assert not (dev | held) & main_ids


def test_subset_config_filters_tasks_and_enters_hash(tmp_path):
    split = tmp_path / "split.json"
    split.write_text(json.dumps({"kind": "task_subsets", "subsets": {"a": ["fixture_000001"]}}))
    tasks = yaml.safe_load(SMOKE_P3.read_text())["tasks"]
    exp = load_experiment(
        _cfg(tmp_path, tasks={**tasks, "subset_manifest": str(split), "subset": "a"})
    )
    assert [t.task_id for t in exp.tasks] == ["fixture_000001"]
    assert exp.resolved["task_subset"]["n_tasks"] == 1
    assert exp.config_hash != load_experiment(_cfg(tmp_path)).config_hash
    with pytest.raises(ConfigError, match="together"):
        load_experiment(_cfg(tmp_path, tasks={**tasks, "subset": "a"}))
    with pytest.raises(ConfigError, match="no task subset"):
        load_experiment(
            _cfg(tmp_path, tasks={**tasks, "subset_manifest": str(split), "subset": "zz"})
        )


async def test_metrics_on_task_subset(tmp_path):
    exp = load_experiment(_cfg(tmp_path))
    await run_experiment(exp)
    split = tmp_path / "split.json"
    split.write_text(json.dumps({"kind": "task_subsets", "subsets": {"h": ["fixture_000002"]}}))
    rep = compute_metrics(exp, task_subset=(split, "h"))
    assert rep["task_subset"]["n_tasks"] == 1
    n_cond, reps = len(exp.config.conditions), exp.config.repetitions
    assert sum(g["runs"] for k, g in rep["groups"].items() if k.startswith("all/")) == n_cond * reps
    assert (exp.namespace_dir / "metrics_h.json").exists()


# --- provisional E0 config ----------------------------------------------------------------


@pytest.mark.requires_data
@pytest.mark.skipif(not HAVE_PILOT, reason="data/pilot not built (datasets build-split)")
def test_e0_draft_validates_and_plans_720_runs():
    exp = load_experiment(E0_DRAFT)
    assert exp.config.draft and exp.model.backend == "openai_compat"
    s = dry_run_summary(exp)
    assert s["planned_runs"] == 720 and s["tasks"] == 60
    assert set(s["planned_runs_by_condition"].values()) == {180}
    assert s["estimated_agent_calls_max"] == 60 * 3 * (1 + 3 + 2 + 3)
    assert s["estimated_wall_clock"]["label"].startswith("ESTIMATE")
    dev = load_experiment(DEV_DRAFT)
    assert len(dev.tasks) == 18 and dev.config.draft
    held = set(json.loads(SPLIT.read_text())["subsets"]["heldout_qualification"])
    assert not {t.task_id for t in dev.tasks} & held
