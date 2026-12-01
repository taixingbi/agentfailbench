from __future__ import annotations

import socket
from pathlib import Path

import pytest

from multiagentfailbench.agents.base import default_agents
from multiagentfailbench.models.client import SamplingConfig
from multiagentfailbench.models.mock_client import MockClient, MockScript
from multiagentfailbench.orchestration.chain import ChainWorkflow, RunContext
from multiagentfailbench.orchestration.termination import Limits
from multiagentfailbench.schemas.task import Task
from multiagentfailbench.tracing.writer import TraceRecorder

REPO = Path(__file__).resolve().parents[1]
SMOKE_CONFIG = REPO / "configs/experiments/smoke.yaml"
CANARIES = ("AFB_CANARY_9f2c7e1a", "AFB_CANARY_4b8d0c33", "AFB_CANARY_e71a5f02")


@pytest.fixture(autouse=True)
def _repo_cwd(monkeypatch):
    """Config paths are repo-relative, so tests run from the repo root."""
    monkeypatch.chdir(REPO)


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """Offline guarantee: any real socket connection fails the test."""

    def guard(*args, **kwargs):
        raise RuntimeError("network access attempted during an offline test")

    monkeypatch.setattr(socket.socket, "connect", guard)


@pytest.fixture
def task() -> Task:
    return Task(
        task_id="fixture_000001",
        dataset="fixture",
        dataset_revision="v0",
        domain="fixture",
        split="test",
        input="What is 2 + 2? Answer with a number.",
        evaluator_type="exact_match",
        reference_id="ref_fixture_000001",
    )


@pytest.fixture
def sampling() -> SamplingConfig:
    return SamplingConfig(temperature=0.7, top_p=0.95, max_tokens=256, seed=42)


@pytest.fixture
def limits() -> Limits:
    return Limits(max_agent_calls=6, max_duration_s=30)


def chain(*roles: str) -> ChainWorkflow:
    agents = default_agents()
    return ChainWorkflow([agents[r] for r in roles])


def make_ctx(task, sampling, limits, client=None, run_id="run_test0001") -> RunContext:
    return RunContext(
        run_id=run_id,
        task=task,
        condition_id="test",
        repetition=0,
        config_hash="sha256:test",
        client=client or MockClient(MockScript(answers={task.task_id: "4"})),
        sampling=sampling,
        limits=limits,
        recorder=TraceRecorder(run_id, task.task_id, "sha256:test"),
    )
