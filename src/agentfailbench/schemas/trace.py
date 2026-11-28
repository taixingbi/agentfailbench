from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from agentfailbench.schemas.common import SCHEMA_VERSION, FrozenModel, Role, SchemaVersion

EventType = Literal[
    "run_start",
    "agent_invocation",
    "model_response",
    "model_error",
    "message_created",
    "message_delivered",
    "fault_injected",
    "tool_invocation",
    "tool_response",
    "recovery_decision",
    "budget_update",
    "termination",
    "evaluation",
]


class TraceEvent(FrozenModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    run_id: str
    task_id: str
    event_id: str
    parent_event_ids: tuple[str, ...] = ()
    event_type: EventType
    agent_role: Role | None = None
    sequence: int = Field(ge=0)
    timestamp_ns: int
    monotonic_ns: int
    payload: dict[str, Any] = Field(default_factory=dict)
    config_hash: str
