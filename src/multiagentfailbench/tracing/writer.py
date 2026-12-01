from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from multiagentfailbench.canonical import canonical_json, to_jsonable
from multiagentfailbench.schemas.common import Role
from multiagentfailbench.schemas.trace import EventType, TraceEvent


class TraceRecorder:
    """Collects one run's events in memory and commits them atomically to one JSONL file.

    An interrupted run leaves no partial trace, so resume can treat "trace file exists" as
    "run completed". Committing never overwrites an existing trace.
    """

    def __init__(self, run_id: str, task_id: str, config_hash: str) -> None:
        self.run_id = run_id
        self.task_id = task_id
        self.config_hash = config_hash
        self.events: list[TraceEvent] = []

    @property
    def last_event_id(self) -> str | None:
        return self.events[-1].event_id if self.events else None

    def emit(
        self,
        event_type: EventType,
        payload: dict[str, Any] | None = None,
        *,
        agent_role: Role | None = None,
        parents: tuple[str, ...] | None = None,
    ) -> TraceEvent:
        seq = len(self.events)
        if parents is None:
            parents = (self.last_event_id,) if self.last_event_id else ()
        by_id = {e.event_id: e.event_hash for e in self.events}
        provisional = TraceEvent(
            run_id=self.run_id,
            task_id=self.task_id,
            event_id=f"{self.run_id}.e{seq:04d}",
            parent_event_ids=parents,
            event_type=event_type,
            agent_role=agent_role,
            sequence=seq,
            timestamp_ns=time.time_ns(),
            monotonic_ns=time.monotonic_ns(),
            payload=to_jsonable(payload or {}),
            config_hash=self.config_hash,
            prev_event_hash=self.events[-1].event_hash if self.events else None,
            parent_event_hashes=tuple(by_id[p] for p in parents),
        )
        event = provisional.model_copy(update={"event_hash": provisional.compute_hash()})
        self.events.append(event)
        return event

    def serialize(self) -> str:
        return "".join(canonical_json(e) + "\n" for e in self.events)

    def commit(self, path: Path) -> None:
        path = Path(path)
        if path.exists():
            raise FileExistsError(f"refusing to overwrite existing trace {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(self.serialize())
            f.flush()
            os.fsync(f.fileno())
        # os.link fails if the target exists, which closes the check-then-write race.
        os.link(tmp, path)
        os.unlink(tmp)
