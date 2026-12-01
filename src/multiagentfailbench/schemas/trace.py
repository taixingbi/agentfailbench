"""Trace event schema.

v0.2.0 (current) adds integrity fields:
  event_hash           sha256 over the canonical event, excluding event_hash itself
  prev_event_hash      event_hash of the preceding event (hash chain; None for the first)
  parent_event_hashes  event_hash of each parent, aligned with parent_event_ids
v0.1.0 traces (written before P2) have none of these fields and are still readable. Their
integrity is limited to message content hashes.

These are integrity checks against accidental corruption and naive edits. They are NOT
authenticity: anyone who can write the file can recompute every hash.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field, model_validator

from multiagentfailbench.canonical import content_hash
from multiagentfailbench.schemas.common import FrozenModel, Role

TRACE_SCHEMA_VERSION = "0.2.0"
TraceSchemaVersion = Literal["0.1.0", "0.2.0"]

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
    "aggregation",
    "budget_update",
    "termination",
    "evaluation",
]


class TraceEvent(FrozenModel):
    schema_version: TraceSchemaVersion = TRACE_SCHEMA_VERSION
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
    prev_event_hash: str | None = None
    parent_event_hashes: tuple[str, ...] | None = None
    event_hash: str | None = None

    def compute_hash(self) -> str:
        return content_hash(self.model_dump(mode="json", exclude={"event_hash"}))

    @model_validator(mode="after")
    def _integrity_fields(self) -> TraceEvent:
        if self.schema_version == "0.1.0":
            if any(
                x is not None
                for x in (self.prev_event_hash, self.parent_event_hashes, self.event_hash)
            ):
                raise ValueError("v0.1.0 events carry no integrity fields")
            return self
        if self.parent_event_hashes is not None and len(self.parent_event_hashes) != len(
            self.parent_event_ids
        ):
            raise ValueError("parent_event_hashes must align with parent_event_ids")
        if self.event_hash is not None and self.event_hash != self.compute_hash():
            raise ValueError(f"event_hash mismatch for {self.event_id}")
        return self
