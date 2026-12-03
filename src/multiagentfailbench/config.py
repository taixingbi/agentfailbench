"""Experiment and model configuration: strict validation, resolution, and hashing.

The config hash covers the experiment config, the resolved model config, the prompt hashes of
all agents in use, and the checksums of the task and reference files. Any change produces a new
hash and therefore a new output namespace. `output_root` and `sandbox_concurrency` are excluded
because they do not affect results.

Fields added after P2 (`samples`, `verifier_reject_policy`, `prompt_set`, `output_policy`,
`draft`, `estimate.seconds_per_call`, `sampling.response_format`) are omitted from the hashed view
while they are at their defaults, so the hashes of existing configs and namespaces do not change.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field, field_validator, model_validator

from multiagentfailbench.agents.base import PROMPT_SETS, AgentSpec, default_agents
from multiagentfailbench.canonical import content_hash, file_sha256
from multiagentfailbench.models.client import SamplingConfig
from multiagentfailbench.models.mock_client import MockScript
from multiagentfailbench.orchestration import ChainWorkflow, SelfConsistencyWorkflow, Workflow
from multiagentfailbench.orchestration.termination import Limits
from multiagentfailbench.schemas.common import (
    ID_PATTERN,
    SCHEMA_VERSION,
    FrozenModel,
    Role,
    SchemaVersion,
)
from multiagentfailbench.schemas.task import Task

MOCK_MODEL_CONFIG = Path("configs/models/mock.yaml")


class ConfigError(ValueError):
    pass


class ModelConfig(FrozenModel):
    name: str = Field(pattern=ID_PATTERN)
    backend: Literal["mock", "openai_compat", "bedrock_converse"]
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
        if self.backend == "bedrock_converse":
            # P12 (D-074): Bedrock settings live in `serving` so no new hashed field is added.
            need = {"region", "price_input_per_m", "price_output_per_m", "price_status"}
            if missing := need - set(self.serving):
                raise ValueError(f"bedrock_converse backend requires serving.{sorted(missing)}")
            if self.base_url_env or self.mock is not None:
                raise ValueError("bedrock_converse takes no base_url_env or mock script")
        if self.backend == "openai_compat":
            if not self.base_url_env:
                raise ValueError("openai_compat backend requires base_url_env")
            if self.mock is not None:
                raise ValueError("mock script is only valid for the mock backend")
        return self


class TaskSourceConfig(FrozenModel):
    tasks_path: Path
    references_path: Path
    # Optional: restrict to one named subset of a task-subsets manifest (e.g. the prompt-dev
    # split, D-030). The manifest's sha256 is part of the config hash.
    subset_manifest: Path | None = None
    subset: str | None = None

    @model_validator(mode="after")
    def _subset_pair(self) -> TaskSourceConfig:
        if (self.subset_manifest is None) != (self.subset is None):
            raise ValueError("tasks.subset_manifest and tasks.subset must be set together")
        return self


class ConditionConfig(FrozenModel):
    id: str = Field(pattern=ID_PATTERN)
    workflow: Literal["chain", "self_consistency"] = "chain"
    agents: tuple[Role, ...] = Field(min_length=1)
    samples: int | None = Field(default=None, ge=2)  # self_consistency only
    verifier_reject_policy: Literal["no_answer", "fallback_candidate"] = "no_answer"

    @model_validator(mode="after")
    def _workflow_fields(self) -> ConditionConfig:
        if self.workflow == "self_consistency":
            if self.samples is None or len(self.agents) != 1:
                raise ValueError("self_consistency needs exactly one agent and `samples`")
            if self.verifier_reject_policy != "no_answer":
                raise ValueError("self_consistency has no verifier reject policy")
        elif self.samples is not None:
            raise ValueError("`samples` is only valid for self_consistency")
        return self

    @property
    def max_calls(self) -> int:
        return self.samples if self.workflow == "self_consistency" else len(self.agents)


# Added after P2; dropped from the hashed view at these default values (see module docstring).
_CONDITION_HASH_DEFAULTS = {"samples": None, "verifier_reject_policy": "no_answer"}


class EstimateConfig(FrozenModel):
    """Dry-run planning assumptions. Reported as estimates, never as measurements."""

    input_tokens_per_call: int = Field(default=1200, ge=0)
    output_tokens_per_call: int = Field(default=350, ge=0)
    # Assumed mean wall-clock seconds per model call at the configured concurrency. Only used to
    # print a labelled wall-clock ESTIMATE in dry runs; replaced by measurements after smoke.
    seconds_per_call: float | None = Field(default=None, gt=0)


OutputPolicy = Literal["strict_json", "server_json_schema"]
# Top-level fields added in P3; dropped from the hashed view at these defaults.
_EXPERIMENT_HASH_DEFAULTS = {
    "prompt_set": "v0",
    "output_policy": "strict_json",
    "draft": False,
    "requires_execution_approval": False,
}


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
    sandbox_concurrency: int = Field(default=4, ge=1, le=64)
    output_root: Path = Path("results/raw")
    estimate: EstimateConfig = EstimateConfig()
    # Prompt family (agents/base.py PROMPT_SETS). v0 = P1 skeletons.
    prompt_set: str = "v0"
    # strict_json: prompt-only JSON, strict parsing (D-009). server_json_schema: additionally send
    # the role's JSON schema as `response_format`, uniformly for every condition (D-028).
    output_policy: OutputPolicy = "strict_json"
    # A draft config may be validated, dry-run and run on the mock backend only (D-029).
    draft: bool = False
    # P6 (D-049): a frozen confirmatory config is non-draft but still needs a separate execution
    # approval record (experiments/runner.py::require_execution_approval) before any real backend
    # may run it. Freezing never authorizes execution. Hash-neutral at its default.
    requires_execution_approval: bool = False

    @model_validator(mode="after")
    def _approval_needs_non_draft(self) -> ExperimentConfig:
        if self.draft and self.requires_execution_approval:
            raise ValueError("requires_execution_approval applies to non-draft configs only")
        return self

    @field_validator("prompt_set")
    @classmethod
    def _known_prompt_set(cls, v: str) -> str:
        if v not in PROMPT_SETS:
            raise ValueError(f"unknown prompt_set {v!r}; known: {sorted(PROMPT_SETS)}")
        return v

    @field_validator("conditions")
    @classmethod
    def _unique_conditions(cls, v: tuple[ConditionConfig, ...]) -> tuple[ConditionConfig, ...]:
        ids = [c.id for c in v]
        if len(ids) != len(set(ids)):
            raise ValueError(f"duplicate condition ids: {ids}")
        return v

    @field_validator("sampling")
    @classmethod
    def _no_config_response_format(cls, v: SamplingConfig) -> SamplingConfig:
        if v.response_format is not None:
            raise ValueError("sampling.response_format is set per call; use output_policy")
        return v

    @model_validator(mode="after")
    def _calls_fit_limits(self) -> ExperimentConfig:
        for c in self.conditions:
            if c.max_calls > self.limits.max_agent_calls:
                raise ValueError(
                    f"condition {c.id!r} needs {c.max_calls} calls > "
                    f"max_agent_calls={self.limits.max_agent_calls}"
                )
        return self

    def hashed_view(self) -> dict:
        d = self.model_dump(mode="json", exclude={"output_root", "sandbox_concurrency"})
        for c in d["conditions"]:
            for k, default in _CONDITION_HASH_DEFAULTS.items():
                if c.get(k) == default:
                    c.pop(k)
        for k, default in _EXPERIMENT_HASH_DEFAULTS.items():
            if d.get(k) == default:
                d.pop(k)
        for k in ("subset_manifest", "subset"):
            if d["tasks"].get(k) is None:
                d["tasks"].pop(k, None)
        if d["estimate"].get("seconds_per_call") is None:
            d["estimate"].pop("seconds_per_call", None)
        for k in ("response_format", "top_k", "repetition_penalty"):
            if d["sampling"].get(k) is None:
                d["sampling"].pop(k, None)
        return d


@dataclass(frozen=True)
class ResolvedExperiment:
    config: ExperimentConfig
    model: ModelConfig
    tasks: tuple[Task, ...]
    workflows: dict[str, Workflow]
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


def load_subset_ids(manifest: Path, subset: str) -> frozenset[str]:
    """Task IDs of one subset of a `kind: task_subsets` manifest."""
    data = json.loads(Path(manifest).read_text(encoding="utf-8"))
    if data.get("kind") != "task_subsets" or subset not in data.get("subsets", {}):
        raise ConfigError(f"{manifest}: no task subset {subset!r}")
    return frozenset(data["subsets"][subset])


def build_workflow(cond: ConditionConfig, agents: dict[Role, AgentSpec]) -> Workflow:
    unknown = [r for r in cond.agents if r not in agents]
    if unknown:
        raise ConfigError(f"condition {cond.id!r}: no agent defined for roles {unknown}")
    try:
        if cond.workflow == "self_consistency":
            assert cond.samples is not None
            return SelfConsistencyWorkflow(agents[cond.agents[0]], cond.samples)
        return ChainWorkflow(
            [agents[r] for r in cond.agents], reject_policy=cond.verifier_reject_policy
        )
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
    subset_info = None
    if cfg.tasks.subset_manifest is not None:
        assert cfg.tasks.subset is not None
        keep = load_subset_ids(cfg.tasks.subset_manifest, cfg.tasks.subset)
        missing = keep - {t.task_id for t in tasks}
        if missing:
            raise ConfigError(
                f"subset {cfg.tasks.subset!r}: ids not in tasks: {sorted(missing)[:5]}"
            )
        tasks = tuple(t for t in tasks if t.task_id in keep)
        subset_info = {
            "name": cfg.tasks.subset,
            "manifest_sha256": file_sha256(cfg.tasks.subset_manifest),
            "n_tasks": len(tasks),
        }
    if not cfg.tasks.references_path.is_file():
        raise ConfigError(f"references file not found: {cfg.tasks.references_path}")

    agents = default_agents(cfg.prompt_set)
    workflows = {c.id: build_workflow(c, agents) for c in cfg.conditions}
    used_roles = sorted({r for c in cfg.conditions for r in c.agents})

    resolved = {
        "experiment": cfg.hashed_view(),
        "model": model.model_dump(mode="json"),
        "backend_override": backend_override,
        **(
            {}
            if cfg.prompt_set == "v0"
            else {
                "prompt_set": {
                    "version": cfg.prompt_set,
                    "status": PROMPT_SETS[cfg.prompt_set].status,
                }
            }
        ),
        "prompts": {
            r: {"version": agents[r].prompt_version, "hash": agents[r].prompt_hash}
            for r in used_roles
        },
        "tasks_sha256": file_sha256(cfg.tasks.tasks_path),
        "references_sha256": file_sha256(cfg.tasks.references_path),
        **({"task_subset": subset_info} if subset_info else {}),
    }
    return ResolvedExperiment(
        config=cfg,
        model=model,
        tasks=tasks,
        workflows=workflows,
        resolved=resolved,
        config_hash=content_hash(resolved),
    )
