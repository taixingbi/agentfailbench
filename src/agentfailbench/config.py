"""Experiment and model configuration: strict validation, resolution, and hashing.

The config hash covers the experiment config, the resolved model config, the prompt hashes of
all agents in use, and the checksums of the task and reference files. Any change produces a new
hash and therefore a new output namespace. `output_root` is excluded because it does not affect
results.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field, field_validator, model_validator

from agentfailbench.agents.base import AgentSpec, default_agents
from agentfailbench.canonical import content_hash, file_sha256
from agentfailbench.models.client import SamplingConfig
from agentfailbench.models.mock_client import MockScript
from agentfailbench.orchestration.chain import ChainWorkflow
from agentfailbench.orchestration.termination import Limits
from agentfailbench.schemas.common import (
    ID_PATTERN,
    SCHEMA_VERSION,
    FrozenModel,
    Role,
    SchemaVersion,
)
from agentfailbench.schemas.task import Task

MOCK_MODEL_CONFIG = Path("configs/models/mock.yaml")


class ConfigError(ValueError):
    pass


class ModelConfig(FrozenModel):
    name: str = Field(pattern=ID_PATTERN)
    backend: Literal["mock", "openai_compat"]
    model_id: str
    model_revision: str | None = None
    tokenizer_revision: str | None = None
    precision: str | None = None
    serving: dict[str, str | int | float | bool | None] = Field(default_factory=dict)
    base_url_env: str | None = None
    api_key_env: str | None = None
    request_timeout_s: float = Field(default=120.0, gt=0)
    transport_retries: int = Field(default=0, ge=0, le=3)
    mock: MockScript | None = None

    @model_validator(mode="after")
    def _backend_fields(self) -> ModelConfig:
        if self.backend == "openai_compat":
            if not self.base_url_env:
                raise ValueError("openai_compat backend requires base_url_env")
            if self.mock is not None:
                raise ValueError("mock script is only valid for the mock backend")
        return self


class TaskSourceConfig(FrozenModel):
    tasks_path: Path
    references_path: Path


class ConditionConfig(FrozenModel):
    id: str = Field(pattern=ID_PATTERN)
    workflow: Literal["chain"] = "chain"
    agents: tuple[Role, ...] = Field(min_length=1)


class EstimateConfig(FrozenModel):
    """Dry-run planning assumptions. Reported as estimates, never as measurements."""

    input_tokens_per_call: int = Field(default=1200, ge=0)
    output_tokens_per_call: int = Field(default=350, ge=0)


class ExperimentConfig(FrozenModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    name: str = Field(pattern=ID_PATTERN)
    description: str = ""
    tasks: TaskSourceConfig
    model: Path
    conditions: tuple[ConditionConfig, ...] = Field(min_length=1)
    repetitions: int = Field(ge=1)
    seed: int
    sampling: SamplingConfig
    limits: Limits
    max_concurrency: int = Field(default=4, ge=1, le=256)
    output_root: Path = Path("results/raw")
    estimate: EstimateConfig = EstimateConfig()

    @field_validator("conditions")
    @classmethod
    def _unique_conditions(cls, v: tuple[ConditionConfig, ...]) -> tuple[ConditionConfig, ...]:
        ids = [c.id for c in v]
        if len(ids) != len(set(ids)):
            raise ValueError(f"duplicate condition ids: {ids}")
        return v


@dataclass(frozen=True)
class ResolvedExperiment:
    config: ExperimentConfig
    model: ModelConfig
    tasks: tuple[Task, ...]
    workflows: dict[str, ChainWorkflow]
    resolved: dict
    config_hash: str

    @property
    def namespace_dir(self) -> Path:
        return self.config.output_root / self.config.name / self.config_hash.split(":")[1][:12]

    def task(self, task_id: str) -> Task:
        for t in self.tasks:
            if t.task_id == task_id:
                return t
        raise KeyError(task_id)


def _load_yaml(path: Path) -> dict:
    if not path.is_file():
        raise ConfigError(f"config file not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: top level must be a mapping")
    return data


def load_model_config(path: Path) -> ModelConfig:
    try:
        return ModelConfig.model_validate(_load_yaml(Path(path)))
    except ValueError as e:
        raise ConfigError(f"{path}: {e}") from e


def load_tasks(path: Path) -> tuple[Task, ...]:
    if not Path(path).is_file():
        raise ConfigError(f"tasks file not found: {path}")
    tasks: list[Task] = []
    with open(path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            if line.strip():
                try:
                    tasks.append(Task.model_validate(json.loads(line)))
                except ValueError as e:
                    raise ConfigError(f"{path}:{lineno}: {e}") from e
    ids = [t.task_id for t in tasks]
    if len(ids) != len(set(ids)):
        raise ConfigError(f"{path}: duplicate task_id")
    if not tasks:
        raise ConfigError(f"{path}: no tasks")
    return tuple(tasks)


def build_workflow(cond: ConditionConfig, agents: dict[Role, AgentSpec]) -> ChainWorkflow:
    unknown = [r for r in cond.agents if r not in agents]
    if unknown:
        raise ConfigError(f"condition {cond.id!r}: no agent defined for roles {unknown}")
    try:
        return ChainWorkflow([agents[r] for r in cond.agents])
    except ValueError as e:
        raise ConfigError(f"condition {cond.id!r}: {e}") from e


def load_experiment(
    path: Path, backend_override: Literal["mock"] | None = None
) -> ResolvedExperiment:
    path = Path(path)
    try:
        cfg = ExperimentConfig.model_validate(_load_yaml(path))
    except ValueError as e:
        raise ConfigError(f"{path}: {e}") from e

    model_path = MOCK_MODEL_CONFIG if backend_override == "mock" else cfg.model
    model = load_model_config(model_path)
    if backend_override == "mock" and model.backend != "mock":
        raise ConfigError(f"{model_path} is not a mock model config")

    tasks = load_tasks(cfg.tasks.tasks_path)
    if not cfg.tasks.references_path.is_file():
        raise ConfigError(f"references file not found: {cfg.tasks.references_path}")

    agents = default_agents()
    workflows = {c.id: build_workflow(c, agents) for c in cfg.conditions}
    used_roles = sorted({r for c in cfg.conditions for r in c.agents})

    resolved = {
        "experiment": cfg.model_dump(mode="json", exclude={"output_root"}),
        "model": model.model_dump(mode="json"),
        "backend_override": backend_override,
        "prompts": {
            r: {"version": agents[r].prompt_version, "hash": agents[r].prompt_hash}
            for r in used_roles
        },
        "tasks_sha256": file_sha256(cfg.tasks.tasks_path),
        "references_sha256": file_sha256(cfg.tasks.references_path),
    }
    return ResolvedExperiment(
        config=cfg,
        model=model,
        tasks=tasks,
        workflows=workflows,
        resolved=resolved,
        config_hash=content_hash(resolved),
    )
