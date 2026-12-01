from __future__ import annotations

from typing import Any, Literal

from pydantic import Field, model_validator

from multiagentfailbench.schemas.common import SCHEMA_VERSION, FrozenModel, SchemaVersion

# "completed" means the workflow produced a final answer. It says nothing about task success,
# which only the independent evaluator decides.
TerminationReason = Literal[
    "completed",
    "rejected",
    "budget_exhausted",
    "invalid_output",
    "tool_failure",
    "model_failure",
    "timeout",
    "max_steps",
    "infrastructure_error",
]

UsageSource = Literal["server_reported", "estimated", "unavailable"]


class Usage(FrozenModel):
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    source: UsageSource

    @model_validator(mode="after")
    def _source_consistency(self) -> Usage:
        has_counts = self.input_tokens is not None and self.output_tokens is not None
        if self.source == "unavailable" and (
            self.input_tokens is not None or self.output_tokens is not None
        ):
            raise ValueError("usage marked unavailable must not carry token counts")
        if self.source != "unavailable" and not has_counts:
            raise ValueError(f"usage source {self.source!r} requires both token counts")
        return self


class UsageTotals(FrozenModel):
    """Per-source accumulators. Server-reported and estimated counts are never summed together."""

    server_reported_input: int = 0
    server_reported_output: int = 0
    server_reported_calls: int = 0
    estimated_input: int = 0
    estimated_output: int = 0
    estimated_calls: int = 0
    unavailable_calls: int = 0

    def add(self, usage: Usage) -> UsageTotals:
        d = self.model_dump()
        if usage.source == "server_reported":
            d["server_reported_input"] += usage.input_tokens
            d["server_reported_output"] += usage.output_tokens
            d["server_reported_calls"] += 1
        elif usage.source == "estimated":
            d["estimated_input"] += usage.input_tokens
            d["estimated_output"] += usage.output_tokens
            d["estimated_calls"] += 1
        else:
            d["unavailable_calls"] += 1
        return UsageTotals(**d)


class EvaluationResult(FrozenModel):
    evaluator: str
    evaluator_version: str
    success: bool
    detail: dict[str, Any] = Field(default_factory=dict)


class RunResult(FrozenModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    run_id: str
    task_id: str
    condition_id: str
    repetition: int = Field(ge=0)
    config_hash: str
    termination_reason: TerminationReason
    termination_detail: str = ""
    final_answer: str | None
    agent_calls: int = Field(ge=0)
    usage: UsageTotals
    latency_ms: float = Field(ge=0)
    evaluation: EvaluationResult | None = None
    # P3 (all optional, so earlier run_status lines still parse):
    evaluation_error: str | None = None  # evaluator infrastructure failure: unscored, re-runnable
    verifier_decision: Literal["accept", "reject", "revise"] | None = None
    candidate_answer: str | None = None  # last candidate before any verdict
    candidate_evaluation: EvaluationResult | None = None  # only when candidate != final answer
    replay_of: str | None = None
    trace_sha256: str | None = None  # sha256 of the committed trace file (P2+)
    trace_head_hash: str | None = None  # last event_hash of the chain (trace schema 0.2.0+)


class ReEvaluation(FrozenModel):
    """Append-only record that scores a run whose evaluation hit an infrastructure error.

    Written to `evaluations.jsonl` next to the run_status it amends. The committed trace is never
    modified; the metrics layer applies the latest re-evaluation for each such run.
    """

    schema_version: SchemaVersion = SCHEMA_VERSION
    run_id: str
    evaluation: EvaluationResult
    candidate_evaluation: EvaluationResult | None = None
    timestamp_ns: int
