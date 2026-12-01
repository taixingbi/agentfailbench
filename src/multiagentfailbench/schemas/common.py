from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

SCHEMA_VERSION = "0.1.0"
SchemaVersion = Literal["0.1.0"]

Role = Literal["planner", "executor", "verifier", "single", "orchestrator"]

# Lowercase identifiers; '/' is forbidden because it delimits request IDs.
ID_PATTERN = r"^[a-z0-9][a-z0-9_.\-]*$"


class FrozenModel(BaseModel):
    """Immutable, strict base model: unknown fields are rejected, assignment is forbidden."""

    model_config = ConfigDict(frozen=True, extra="forbid")
