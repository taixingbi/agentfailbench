"""Role-separated agents: prompt template + context-visibility policy + output parser.

An agent sees only (a) the agent-visible Task and (b) the *content* of inbox messages of the
types it is allowed to see. It never sees message IDs, hashes, trace events, injection metadata,
or References.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from importlib import resources

from pydantic import ValidationError

from agentfailbench.canonical import canonical_json, sha256_hex
from agentfailbench.models.client import ChatMessage
from agentfailbench.schemas.common import FrozenModel, Role
from agentfailbench.schemas.message import (
    CandidateContent,
    Message,
    MessageType,
    PlanContent,
    VerdictContent,
)
from agentfailbench.schemas.task import Task

_OUTPUT_MODELS: dict[str, type[PlanContent | CandidateContent | VerdictContent]] = {
    "plan": PlanContent,
    "candidate": CandidateContent,
    "verdict": VerdictContent,
}
_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.S)


class ParseFailure(FrozenModel):
    reason: str
    detail: str = ""


def _extract_json_object(text: str) -> dict | None:
    m = _FENCE_RE.match(text)
    candidate = m.group(1) if m else text.strip()
    for attempt in (candidate, candidate[candidate.find("{") : candidate.rfind("}") + 1]):
        if not attempt:
            continue
        try:
            obj = json.loads(attempt)
        except ValueError:
            continue
        if isinstance(obj, dict):
            return obj
    return None


@dataclass(frozen=True)
class AgentSpec:
    role: Role
    output_type: MessageType
    prompt_name: str
    visible_message_types: tuple[MessageType, ...] = ()

    @cached_property
    def prompt_template(self) -> str:
        return (
            resources.files("agentfailbench.agents.prompts")
            .joinpath(f"{self.prompt_name}.txt")
            .read_text(encoding="utf-8")
        )

    @property
    def prompt_version(self) -> str:
        return self.prompt_name

    @cached_property
    def prompt_hash(self) -> str:
        return "sha256:" + sha256_hex(self.prompt_template)

    def build_context(self, task: Task, inbox: Sequence[Message]) -> list[ChatMessage]:
        parts = [f"TASK:\n{task.input}"]
        for m in inbox:
            if m.message_type not in self.visible_message_types:
                continue
            view = m.content.model_dump(mode="json", exclude={"kind"})
            parts.append(
                f"UPSTREAM {m.message_type.upper()} FROM {m.sender.upper()}:\n"
                f"{canonical_json(view)}"
            )
        return [
            ChatMessage(role="system", content=self.prompt_template),
            ChatMessage(role="user", content="\n\n".join(parts)),
        ]

    def parse(self, text: str) -> PlanContent | CandidateContent | VerdictContent | ParseFailure:
        obj = _extract_json_object(text)
        if obj is None:
            return ParseFailure(reason="no_json_object", detail=text[:500])
        obj = {k: v for k, v in obj.items() if k != "kind"}
        try:
            return _OUTPUT_MODELS[self.output_type].model_validate(
                {**obj, "kind": self.output_type}
            )
        except ValidationError as e:
            return ParseFailure(reason="schema_violation", detail=str(e)[:1000])


def default_agents() -> dict[Role, AgentSpec]:
    """Context-visibility protocol from master plan §8.3 (restricted variant)."""
    return {
        "planner": AgentSpec("planner", "plan", "planner_v0"),
        "executor": AgentSpec("executor", "candidate", "executor_v0", ("plan",)),
        "verifier": AgentSpec("verifier", "verdict", "verifier_v0", ("candidate",)),
        "single": AgentSpec("single", "candidate", "single_v0"),
    }
