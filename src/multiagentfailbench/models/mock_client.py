"""Deterministic mock model for offline infrastructure tests.

The output is a pure function of (role, task_id, input messages, script). Free-text fields embed
a digest of the input messages, so identical inputs give identical outputs and any upstream change
is visible downstream. That makes counterfactual replay testable without a GPU.

The mock never sees References. Scripted answers are part of the mock's own config.
"""

from __future__ import annotations

import asyncio
import json
from typing import Literal

from pydantic import Field

from multiagentfailbench.canonical import canonical_json, sha256_hex
from multiagentfailbench.models.client import (
    ChatMessage,
    ModelResponse,
    SamplingConfig,
    parse_request_id,
)
from multiagentfailbench.models.errors import MODEL_ERROR_KINDS, ModelError
from multiagentfailbench.schemas.common import FrozenModel, Role
from multiagentfailbench.schemas.result import Usage

MockFailureKind = Literal[
    "timeout",
    "connection",
    "http_4xx",
    "http_5xx",
    "malformed_response",
    "context_length",
    "empty_output",
    # Successful HTTP responses whose *content* is unusable:
    "malformed_json",
    "truncated",
    "invalid_schema",
]


class MockFailure(FrozenModel):
    role: Role
    kind: MockFailureKind
    task_id: str | None = None  # None = all tasks
    position: int | None = None  # None = any chain position


class MockScript(FrozenModel):
    answers: dict[str, str] = Field(default_factory=dict)  # task_id -> executor/single answer
    default_answer: str = "0"
    verifier_decision: Literal["accept", "reject"] = "accept"
    failures: tuple[MockFailure, ...] = ()
    delay_s: float = Field(default=0.0, ge=0.0)


class MockClient:
    model_id = "mock-deterministic-v0"

    def __init__(self, script: MockScript | None = None) -> None:
        self.script = script or MockScript()
        self.requests: list[tuple[str, list[ChatMessage]]] = []

    async def aclose(self) -> None:
        return None

    def _failure(self, role: str, task_id: str, position: int) -> MockFailure | None:
        for f in self.script.failures:
            if (
                f.role == role
                and (f.task_id is None or f.task_id == task_id)
                and (f.position is None or f.position == position)
            ):
                return f
        return None

    def _payload(self, role: str, task_id: str, digest: str) -> dict:
        if role == "planner":
            return {
                "subtasks": [f"mock-subtask-{digest}"],
                "assumptions": [],
                "facts": [f"mock-fact-{digest}"],
            }
        if role in ("executor", "single"):
            return {
                "answer": self.script.answers.get(task_id, self.script.default_answer),
                "reasoning": f"mock-reasoning-{digest}",
                "intermediate": [],
            }
        if role == "verifier":
            return {
                "decision": self.script.verifier_decision,
                "rationale": f"mock-rationale-{digest}",
            }
        raise ValueError(f"mock has no behavior for role {role!r}")

    async def generate(
        self, messages: list[ChatMessage], sampling: SamplingConfig, request_id: str
    ) -> ModelResponse:
        key = parse_request_id(request_id)
        self.requests.append((request_id, list(messages)))
        if self.script.delay_s:
            await asyncio.sleep(self.script.delay_s)

        failure = self._failure(key.role, key.task_id, key.position)
        if failure is not None and failure.kind in MODEL_ERROR_KINDS:
            raise ModelError(failure.kind, "mock-scripted failure", request_id=request_id)  # type: ignore[arg-type]

        digest = sha256_hex(canonical_json(messages))[:12]
        text = json.dumps(self._payload(key.role, key.task_id, digest), sort_keys=True)
        finish = "stop"
        if failure is not None:
            if failure.kind == "malformed_json":
                text = "I believe the answer is probably fine."
            elif failure.kind == "truncated":
                text, finish = text[: len(text) // 2], "length"
            elif failure.kind == "invalid_schema":
                text = json.dumps({"unexpected_field": True})

        usage = Usage(
            input_tokens=sum(len(m.content.split()) for m in messages),
            output_tokens=len(text.split()),
            source="estimated",
        )
        return ModelResponse(
            request_id=request_id,
            model_id=self.model_id,
            text=text,
            finish_reason=finish,  # type: ignore[arg-type]
            usage=usage,
            latency_ms=0.0,
            transport_attempts=1,
            raw={"mock": True},
        )
