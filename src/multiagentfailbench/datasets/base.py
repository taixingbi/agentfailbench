"""Adapter contract: raw records -> (agent-visible Task, hidden Reference) pairs.

Adapters are pure functions of the pinned raw files. Eligibility rules are fixed before
sampling and never depend on model behavior.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from multiagentfailbench.datasets.sources import DatasetSource
from multiagentfailbench.schemas.task import Reference, Task


@dataclass(frozen=True)
class NormalizedRecord:
    task: Task
    reference: Reference
    eligible: bool
    exclusion_reason: str = ""


class DatasetAdapter(Protocol):
    name: str
    adapter_version: str

    def records(
        self, source: DatasetSource, raw_root: Path = ...
    ) -> Iterator[NormalizedRecord]: ...


def check_no_leak(task: Task, reference: Reference, fields: list[str]) -> None:
    """Fail if hidden reference strings appear in agent-visible task fields."""
    visible = task.input + " " + " ".join(str(v) for v in task.metadata.values())
    for f in fields:
        v = reference.extra.get(f) if f not in Reference.model_fields else getattr(reference, f)
        if isinstance(v, str) and len(v) >= 20 and v in visible:
            raise ValueError(f"{task.task_id}: hidden field {f!r} leaks into the task")
