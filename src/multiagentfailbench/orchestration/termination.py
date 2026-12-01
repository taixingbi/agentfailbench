from __future__ import annotations

import time
from collections.abc import Callable

from pydantic import Field

from multiagentfailbench.schemas.common import FrozenModel
from multiagentfailbench.schemas.result import TerminationReason


class Limits(FrozenModel):
    max_agent_calls: int = Field(ge=1)
    max_duration_s: float = Field(gt=0)
    max_tool_calls: int = Field(default=0, ge=0)
    max_recovery_attempts: int = Field(default=0, ge=0)


class Terminate(Exception):
    def __init__(self, reason: TerminationReason, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason: TerminationReason = reason
        self.detail = detail


class BudgetTracker:
    """Enforces per-run hard limits. Every check happens *before* the resource is spent."""

    def __init__(self, limits: Limits, clock: Callable[[], float] = time.monotonic) -> None:
        self.limits = limits
        self._clock = clock
        self.started = clock()
        self.agent_calls = 0
        self.tool_calls = 0
        self.recovery_attempts = 0

    def elapsed_s(self) -> float:
        return self._clock() - self.started

    def remaining_s(self) -> float:
        return self.limits.max_duration_s - self.elapsed_s()

    def before_agent_call(self) -> None:
        if self.agent_calls >= self.limits.max_agent_calls:
            raise Terminate("max_steps", f"max_agent_calls={self.limits.max_agent_calls} reached")
        if self.remaining_s() <= 0:
            raise Terminate("timeout", f"max_duration_s={self.limits.max_duration_s} exceeded")
        self.agent_calls += 1

    def before_tool_call(self) -> None:
        if self.tool_calls >= self.limits.max_tool_calls:
            raise Terminate("budget_exhausted", "max_tool_calls reached")
        self.tool_calls += 1

    def before_recovery(self) -> None:
        if self.recovery_attempts >= self.limits.max_recovery_attempts:
            raise Terminate("budget_exhausted", "max_recovery_attempts reached")
        self.recovery_attempts += 1

    def snapshot(self) -> dict[str, float | int]:
        return {
            "agent_calls": self.agent_calls,
            "agent_calls_remaining": self.limits.max_agent_calls - self.agent_calls,
            "tool_calls": self.tool_calls,
            "recovery_attempts": self.recovery_attempts,
            "elapsed_s": round(self.elapsed_s(), 6),
        }
