from __future__ import annotations

from typing import Any, Literal, NamedTuple, Protocol, runtime_checkable

from pydantic import Field

from multiagentfailbench.schemas.common import FrozenModel, Role
from multiagentfailbench.schemas.result import Usage

FinishReason = Literal["stop", "length", "tool_calls", "content_filter", "unknown"]


class ChatMessage(FrozenModel):
    role: Literal["system", "user", "assistant"]
    content: str


class SamplingConfig(FrozenModel):
    temperature: float = Field(ge=0.0, le=2.0)
    top_p: float = Field(default=1.0, gt=0.0, le=1.0)
    max_tokens: int = Field(ge=1)
    seed: int | None = None
    # vLLM sampling extensions. None = not sent. vLLM then applies the model's
    # generation_config.json defaults (e.g. Qwen2.5: top_k=20, repetition_penalty=1.05), so
    # E0 configs set them explicitly (D-031). Dropped from the config hash when None.
    top_k: int | None = Field(default=None, ge=-1)
    repetition_penalty: float | None = Field(default=None, gt=0.0)
    stop: tuple[str, ...] = ()
    # OpenAI-style `response_format` (server-enforced structured output). Never set in configs;
    # the orchestrator sets it per call when output_policy is server_json_schema (D-028).
    response_format: dict[str, Any] | None = None


class ModelResponse(FrozenModel):
    request_id: str
    model_id: str
    text: str
    finish_reason: FinishReason
    usage: Usage
    latency_ms: float = Field(ge=0)
    transport_attempts: int = Field(ge=1)
    raw: dict[str, Any] = Field(default_factory=dict)


@runtime_checkable
class ModelClient(Protocol):
    model_id: str

    async def generate(
        self,
        messages: list[ChatMessage],
        sampling: SamplingConfig,
        request_id: str,
    ) -> ModelResponse: ...

    async def aclose(self) -> None: ...


class RequestKey(NamedTuple):
    run_id: str
    task_id: str
    role: Role
    position: int


def make_request_id(run_id: str, task_id: str, role: Role, position: int) -> str:
    for part in (run_id, task_id):
        if "/" in part:
            raise ValueError(f"identifier {part!r} must not contain '/'")
    return f"{run_id}/{task_id}/{role}/{position}"


def parse_request_id(request_id: str) -> RequestKey:
    run_id, task_id, role, position = request_id.split("/")
    return RequestKey(run_id, task_id, role, int(position))  # type: ignore[arg-type]
