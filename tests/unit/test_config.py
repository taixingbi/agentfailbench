from pathlib import Path

import pytest
import yaml

from multiagentfailbench.config import ConfigError, load_experiment, load_model_config

from ..conftest import SMOKE_CONFIG


def _write(tmp_path: Path, mutate) -> Path:
    data = yaml.safe_load(SMOKE_CONFIG.read_text())
    mutate(data)
    p = tmp_path / "cfg.yaml"
    p.write_text(yaml.safe_dump(data))
    return p


def test_smoke_config_loads_and_hash_is_stable():
    a = load_experiment(SMOKE_CONFIG)
    b = load_experiment(SMOKE_CONFIG)
    assert a.config_hash == b.config_hash and a.config_hash.startswith("sha256:")
    assert len(a.tasks) == 3 and set(a.workflows) == {
        "b0_single",
        "b2_planner_executor",
        "b3_planner_executor_verifier",
    }


def test_hash_changes_with_config_but_not_output_root(tmp_path):
    base = load_experiment(SMOKE_CONFIG).config_hash
    changed = load_experiment(_write(tmp_path, lambda d: d.update(repetitions=3)))
    assert changed.config_hash != base
    moved = load_experiment(_write(tmp_path, lambda d: d.update(output_root="elsewhere")))
    assert moved.config_hash == base


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.update(unknown_key=1),
        lambda d: d.update(repetitions=0),
        lambda d: d["sampling"].update(temperature=5),
        lambda d: d["limits"].update(max_agent_calls=0),
        lambda d: d.update(
            conditions=[{"id": "x", "agents": ["planner"]}, {"id": "x", "agents": ["single"]}]
        ),
        lambda d: d.update(conditions=[{"id": "x", "agents": ["executor"]}]),  # needs a plan
        lambda d: d.update(conditions=[{"id": "x", "agents": ["planner"]}]),  # no final answer
        lambda d: d.update(conditions=[{"id": "x", "agents": ["planner", "planner", "executor"]}]),
        lambda d: d["tasks"].update(tasks_path="missing.jsonl"),
        lambda d: d.update(model="configs/models/missing.yaml"),
    ],
)
def test_invalid_configs_fail_explicitly(tmp_path, mutate):
    with pytest.raises(ConfigError):
        load_experiment(_write(tmp_path, mutate))


def test_openai_model_requires_endpoint_env(tmp_path):
    p = tmp_path / "m.yaml"
    p.write_text("name: x\nbackend: openai_compat\nmodel_id: m\n")
    with pytest.raises(ConfigError, match="base_url_env"):
        load_model_config(p)
    assert load_model_config(Path("configs/models/qwen2.5-7b-vllm.yaml")).base_url_env


def test_backend_override_uses_mock_and_changes_namespace(tmp_path):
    p = _write(tmp_path, lambda d: d.update(model="configs/models/qwen2.5-7b-vllm.yaml"))
    real = load_experiment(p)
    mocked = load_experiment(p, backend_override="mock")
    assert real.model.backend == "openai_compat" and mocked.model.backend == "mock"
    assert real.config_hash != mocked.config_hash


def test_vllm_sampling_extensions_hash_neutral_when_unset(tmp_path):
    # D-031: adding the optional fields must not move existing namespaces; setting them must.
    base = load_experiment(SMOKE_CONFIG).config_hash
    explicit_none = _write(
        tmp_path, lambda d: d["sampling"].update(top_k=None, repetition_penalty=None)
    )
    assert load_experiment(explicit_none).config_hash == base
    pinned = _write(tmp_path, lambda d: d["sampling"].update(top_k=20, repetition_penalty=1.05))
    assert load_experiment(pinned).config_hash != base
