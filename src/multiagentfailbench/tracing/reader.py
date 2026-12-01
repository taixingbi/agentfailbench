from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from multiagentfailbench.schemas.message import Message
from multiagentfailbench.schemas.trace import TraceEvent


class TraceIntegrityError(ValueError):
    pass


@dataclass(frozen=True)
class Trace:
    events: tuple[TraceEvent, ...]

    @property
    def run_id(self) -> str:
        return self.events[0].run_id

    @property
    def task_id(self) -> str:
        return self.events[0].task_id

    @property
    def config_hash(self) -> str:
        return self.events[0].config_hash

    @property
    def schema_version(self) -> str:
        return self.events[0].schema_version

    @property
    def head_hash(self) -> str | None:
        """Hash of the last event: commits to the whole chain for v0.2.0 traces."""
        return self.events[-1].event_hash

    def of_type(self, event_type: str) -> list[TraceEvent]:
        return [e for e in self.events if e.event_type == event_type]

    def messages(self) -> list[Message]:
        """All messages in this run, including replayed upstream ones, in creation order.

        Re-validation recomputes every content hash, so a tampered trace fails here.
        """
        return [
            Message.model_validate(e.payload["message"]) for e in self.of_type("message_created")
        ]

    def message(self, message_id: str) -> Message:
        for m in self.messages():
            if m.message_id == message_id:
                return m
        raise KeyError(message_id)

    def termination(self) -> TraceEvent:
        terms = self.of_type("termination")
        if len(terms) != 1:
            raise TraceIntegrityError(f"expected exactly one termination event, got {len(terms)}")
        return terms[0]

    def validate(self) -> None:
        if not self.events:
            raise TraceIntegrityError("empty trace")
        if self.events[0].event_type != "run_start":
            raise TraceIntegrityError("first event must be run_start")
        versions = {e.schema_version for e in self.events}
        if len(versions) != 1:
            raise TraceIntegrityError(f"mixed trace schema versions {sorted(versions)}")
        hashed = versions == {"0.2.0"}
        hashes: dict[str, str | None] = {}
        seen: set[str] = set()
        for i, e in enumerate(self.events):
            if e.sequence != i:
                raise TraceIntegrityError(f"sequence gap at index {i}: {e.sequence}")
            if e.run_id != self.run_id or e.task_id != self.task_id:
                raise TraceIntegrityError(f"event {e.event_id} belongs to another run/task")
            if e.config_hash != self.config_hash:
                raise TraceIntegrityError(f"event {e.event_id} has a different config_hash")
            if e.event_id in seen:
                raise TraceIntegrityError(f"duplicate event_id {e.event_id}")
            missing = [p for p in e.parent_event_ids if p not in seen]
            if missing:
                raise TraceIntegrityError(
                    f"event {e.event_id} references unknown parents {missing}"
                )
            if hashed:
                if e.event_hash is None or e.event_hash != e.compute_hash():
                    raise TraceIntegrityError(f"event {e.event_id}: event_hash invalid")
                expected_prev = self.events[i - 1].event_hash if i else None
                if e.prev_event_hash != expected_prev:
                    raise TraceIntegrityError(f"event {e.event_id}: hash chain broken")
                if e.parent_event_hashes != tuple(hashes[p] for p in e.parent_event_ids):
                    raise TraceIntegrityError(f"event {e.event_id}: parent hash mismatch")
            hashes[e.event_id] = e.event_hash
            seen.add(e.event_id)
        term = self.termination()
        after = [e.event_type for e in self.events[term.sequence + 1 :]]
        if any(t != "evaluation" for t in after):
            raise TraceIntegrityError(f"only evaluation may follow termination, got {after}")
        ids = [m.message_id for m in self.messages()]
        if len(ids) != len(set(ids)):
            raise TraceIntegrityError("duplicate message_id")


def read_trace(path: str | Path) -> Trace:
    events = []
    with open(path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                events.append(TraceEvent.model_validate(json.loads(line)))
            except Exception as e:
                raise TraceIntegrityError(f"{path}:{lineno}: {e}") from e
    trace = Trace(tuple(events))
    trace.validate()
    return trace
