"""Fault specification and injection result (master plan §10.3–10.4). Operators arrive in P4."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from multiagentfailbench.schemas.common import FrozenModel

FaultType = Literal[
    "information_loss",
    "factual_corruption",
    "instruction_conflict",
    "tool_failure",
    "premature_termination",
    "placebo_format",
    "placebo_paraphrase",
]
FaultLocation = Literal["planner_to_executor", "executor_to_verifier", "tool", "control_flow"]
Severity = Literal["S0", "S1", "S2", "S3"]


class FaultSpec(FrozenModel):
    id: str = Field(min_length=1)
    type: FaultType
    location: FaultLocation
    severity: Severity
    seed: int
    occurrence: int = Field(default=1, ge=1)
    target_field: str | None = None
    max_mutations: int = Field(default=1, ge=0)


class InjectionResult(FrozenModel):
    fault_id: str
    attempted: bool
    applicable: bool
    applied: bool
    structurally_valid: bool | None
    semantically_valid: bool | None
    original_hash: str
    mutated_hash: str | None
    changed_fields: tuple[str, ...] = ()
    validation_reason: str

    @model_validator(mode="after")
    def _consistency(self) -> InjectionResult:
        if self.applied and not (self.attempted and self.applicable):
            raise ValueError("applied implies attempted and applicable")
        if self.applicable and not self.attempted:
            raise ValueError("applicable implies attempted")
        if self.applied and self.mutated_hash is None:
            raise ValueError("applied injection must record mutated_hash")
        if not self.applied and self.mutated_hash is not None:
            raise ValueError("non-applied injection must not record mutated_hash")
        return self
