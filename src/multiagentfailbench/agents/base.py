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

from multiagentfailbench.canonical import canonical_json, sha256_hex
from multiagentfailbench.models.client import ChatMessage
from multiagentfailbench.schemas.common import FrozenModel, Role
from multiagentfailbench.schemas.message import (
    CandidateContent,
    Message,
    MessageType,
    PlanContent,
    VerdictContent,
)
from multiagentfailbench.schemas.task import Task

_OUTPUT_MODELS: dict[str, type[PlanContent | CandidateContent | VerdictContent]] = {
    "plan": PlanContent,
    "candidate": CandidateContent,
    "verdict": VerdictContent,
}
# Key order of the v1 output contracts: reasoning before the answer (models emit JSON in order).
OUTPUT_KEY_ORDER: dict[str, tuple[str, ...]] = {
    "plan": ("facts", "assumptions", "subtasks"),
    "candidate": ("reasoning", "intermediate", "answer"),
    "verdict": ("rationale", "decision", "answer"),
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


ANSWER_FORMAT_SLOT = "<<ANSWER_FORMAT>>"


def _read_prompt_file(name: str) -> str:
    return (
        resources.files("multiagentfailbench.agents.prompts")
        .joinpath(name)
        .read_text(encoding="utf-8")
    )


@dataclass(frozen=True)
class AgentSpec:
    role: Role
    output_type: MessageType
    prompt_name: str
    visible_message_types: tuple[MessageType, ...] = ()
    # Name of a JSON file mapping domain -> answer-format line. When set, the template must
    # contain ANSWER_FORMAT_SLOT, and the prompt hash covers the template and every format line.
    answer_formats_name: str | None = None

    @cached_property
    def prompt_template(self) -> str:
        return _read_prompt_file(f"{self.prompt_name}.txt")

    @cached_property
    def answer_formats(self) -> dict[str, str]:
        if self.answer_formats_name is None:
            return {}
        formats = json.loads(_read_prompt_file(self.answer_formats_name))
        if not isinstance(formats, dict) or not all(
            isinstance(k, str) and isinstance(v, str) and v.strip() for k, v in formats.items()
        ):
            raise ValueError(f"{self.answer_formats_name}: expected a mapping of domain -> text")
        return formats

    @property
    def prompt_version(self) -> str:
        return self.prompt_name

    @cached_property
    def prompt_hash(self) -> str:
        if self.answer_formats_name is None:
            # v0 behaviour: the hash of the template alone (keeps P1/P2 config hashes stable).
            return "sha256:" + sha256_hex(self.prompt_template)
        return "sha256:" + sha256_hex(
            canonical_json(
                {"template": self.prompt_template, "answer_formats": self.answer_formats}
            )
        )

    def response_format(self) -> dict:
        """OpenAI-style json_schema response_format for this role's output contract (D-028)."""
        schema = _OUTPUT_MODELS[self.output_type].model_json_schema()
        props = schema["properties"]
        props.pop("kind", None)
        schema["properties"] = {k: props[k] for k in OUTPUT_KEY_ORDER[self.output_type]}
        schema.pop("title", None)
        for prop in schema["properties"].values():
            prop.pop("default", None)
            prop.pop("title", None)
        schema["required"] = list(schema["properties"])
        schema["additionalProperties"] = False
        return {
            "type": "json_schema",
            "json_schema": {"name": f"{self.output_type}_output", "schema": schema, "strict": True},
        }

    def system_prompt(self, task: Task) -> str:
        if self.answer_formats_name is None:
            return self.prompt_template
        if task.domain not in self.answer_formats:
            raise ValueError(f"{self.prompt_name}: no answer format for domain {task.domain!r}")
        return self.prompt_template.replace(ANSWER_FORMAT_SLOT, self.answer_formats[task.domain])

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
            ChatMessage(role="system", content=self.system_prompt(task)),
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


@dataclass(frozen=True)
class PromptSet:
    """A versioned family of prompts. `status` is informational and recorded in the config."""

    version: str
    status: str  # "skeleton" (v0), "unqualified" (drafts), later "qualified" / "frozen"
    specs: dict[str, AgentSpec]


def _v1_family(version: str, status: str) -> PromptSet:
    """A v1-family draft: one file per role plus answer_formats_<version>.json."""
    fmt = f"answer_formats_{version}.json"
    return PromptSet(
        version,
        status,
        {
            "planner": AgentSpec("planner", "plan", f"planner_{version}"),
            "executor": AgentSpec("executor", "candidate", f"executor_{version}", ("plan",), fmt),
            "verifier": AgentSpec(
                "verifier", "verdict", f"verifier_{version}", ("candidate",), fmt
            ),
            "single": AgentSpec("single", "candidate", f"single_{version}", (), fmt),
            # Self-refinement: the single agent revising its own candidate. Drafted and
            # contract-tested only; no workflow uses it yet (see D-027).
            "self_refine": AgentSpec(
                "single", "candidate", f"self_refine_{version}", ("candidate",), fmt
            ),
        },
    )


def _p10_family(
    rev: str, verifier: bool, planner_executor: bool, pe_rev: str | None = None
) -> PromptSet:
    """P10-B04 2x2 (D-058): strengthened verifier and/or planner+executor; other roles are the
    unchanged v1 files (identical hashes). Revisions s1..s3 are developed on p10_dev only."""
    v1 = _v1_family("v1", "qualified").specs
    fmt = "answer_formats_v1.json"
    specs = dict(v1)
    if planner_executor:
        pr = pe_rev or rev
        specs["planner"] = AgentSpec("planner", "plan", f"planner_{pr}_p10")
        specs["executor"] = AgentSpec("executor", "candidate", f"executor_{pr}_p10", ("plan",), fmt)
    if verifier:
        specs["verifier"] = AgentSpec(
            "verifier", "verdict", f"verifier_{rev}_p10", ("candidate",), fmt
        )
    tag = "both" if verifier and planner_executor else ("v" if verifier else "pe")
    return PromptSet(f"v1-p10{tag}-{rev}", "exploratory", specs)


# Context-visibility protocol from master plan §8.3 (restricted variant), identical across sets.
PROMPT_SETS: dict[str, PromptSet] = {
    "v0": PromptSet(
        "v0",
        "skeleton",
        {
            "planner": AgentSpec("planner", "plan", "planner_v0"),
            "executor": AgentSpec("executor", "candidate", "executor_v0", ("plan",)),
            "verifier": AgentSpec("verifier", "verdict", "verifier_v0", ("candidate",)),
            "single": AgentSpec("single", "candidate", "single_v0"),
        },
    ),
    # Revisions in G03 (prompts/CHANGELOG.md); used versions are never edited (D-026).
    "v1-draft.1": _v1_family("v1-draft.1", "unqualified"),
    "v1-draft.2": _v1_family("v1-draft.2", "unqualified"),
    # G07-B02: v1-draft.2 copied byte-for-byte; same prompt hashes (D-035).
    "v1": _v1_family("v1", "qualified"),
    # P8 (exploratory, D-054): v1 roles unchanged (same files, same hashes) plus a strong
    # plan-solve-check single agent. Never used by a confirmatory config.
    **{
        f"v1-p10{tag}-{rev}": _p10_family(rev, v, pe)
        for rev in ("s1",)
        for tag, v, pe in (("v", True, False), ("pe", False, True), ("both", True, True))
    },
    # s2 (dev revision 2): verifier only; planner/executor stay at s1 (frozen after dev rev 1).
    "v1-p10v-s2": _p10_family("s2", True, False),
    "v1-p10both-s2": _p10_family("s2", True, True, pe_rev="s1"),
    "v1-p8x": PromptSet(
        "v1-p8x",
        "exploratory",
        {
            **{k: v for k, v in _v1_family("v1", "qualified").specs.items() if k != "single"},
            "single": AgentSpec(
                "single", "candidate", "single_strong_p8x", (), "answer_formats_v1.json"
            ),
        },
    ),
}
_ROLES: tuple[Role, ...] = ("planner", "executor", "verifier", "single")


def default_agents(prompt_set: str = "v0") -> dict[Role, AgentSpec]:
    """Role -> AgentSpec for the workflows. Extra specs in a set (e.g. self_refine) are omitted."""
    if prompt_set not in PROMPT_SETS:
        raise KeyError(f"unknown prompt set {prompt_set!r}; known: {sorted(PROMPT_SETS)}")
    specs = PROMPT_SETS[prompt_set].specs
    return {r: specs[r] for r in _ROLES}
