"""Task (agent-visible) and Reference (hidden) schemas.

These are deliberately separate types stored in separate files. Only
`multiagentfailbench.evaluators` may load References; agents and orchestration only ever
receive `Task`.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from multiagentfailbench.schemas.common import (
    ID_PATTERN,
    SCHEMA_VERSION,
    FrozenModel,
    SchemaVersion,
)

Domain = Literal["math", "code", "qa", "fixture"]


class Task(FrozenModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    task_id: str = Field(pattern=ID_PATTERN)
    dataset: str = Field(pattern=ID_PATTERN)
    dataset_revision: str = Field(min_length=1)
    domain: Domain
    split: str = Field(min_length=1)
    input: str = Field(min_length=1)
    metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)
    evaluator_type: str = Field(min_length=1)
    reference_id: str = Field(min_length=1)


class Reference(FrozenModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    reference_id: str = Field(min_length=1)
    answer: str | None = None
    tests: str | None = None
    supporting_facts: tuple[tuple[str, int], ...] | None = None
    extra: dict[str, Any] = Field(default_factory=dict)
