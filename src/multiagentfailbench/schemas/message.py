"""Inter-agent message schema.

Messages are immutable. `content_hash` is verified on construction, so a message whose content
has been altered without re-hashing cannot be instantiated. Mutations (fault injection, placebo)
produce a *new* message via `Message.derive`, linked to the original through `parent_message_ids`.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from multiagentfailbench.canonical import content_hash
from multiagentfailbench.schemas.common import (
    ID_PATTERN,
    SCHEMA_VERSION,
    FrozenModel,
    Role,
    SchemaVersion,
)

MessageType = Literal["plan", "candidate", "verdict"]


class PlanContent(FrozenModel):
    kind: Literal["plan"] = "plan"
    subtasks: tuple[str, ...] = ()
    assumptions: tuple[str, ...] = ()
    facts: tuple[str, ...] = ()


class CandidateContent(FrozenModel):
    kind: Literal["candidate"] = "candidate"
    answer: str
    reasoning: str = ""
    intermediate: tuple[str, ...] = ()


class VerdictContent(FrozenModel):
    kind: Literal["verdict"] = "verdict"
    decision: Literal["accept", "reject", "revise"]
    answer: str | None = None
    rationale: str = ""

    @model_validator(mode="after")
    def _revise_needs_answer(self) -> VerdictContent:
        if self.decision == "revise" and self.answer is None:
            raise ValueError("a 'revise' verdict must carry a revised answer")
        return self


MessageContent = Annotated[
    PlanContent | CandidateContent | VerdictContent, Field(discriminator="kind")
]


class Message(FrozenModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    message_id: str = Field(pattern=ID_PATTERN)
    run_id: str = Field(pattern=ID_PATTERN)
    sender: Role
    receiver: Role
    message_type: MessageType
    sequence: int = Field(ge=0)
    content: MessageContent
    parent_message_ids: tuple[str, ...] = ()
    content_hash: str

    @model_validator(mode="after")
    def _check_integrity(self) -> Message:
        if self.content.kind != self.message_type:
            raise ValueError(
                f"message_type {self.message_type!r} does not match content kind "
                f"{self.content.kind!r}"
            )
        expected = content_hash(self.content)
        if self.content_hash != expected:
            raise ValueError("content_hash does not match content")
        if self.sender == self.receiver:
            raise ValueError("sender and receiver must differ")
        return self

    @classmethod
    def create(
        cls,
        *,
        message_id: str,
        run_id: str,
        sender: Role,
        receiver: Role,
        sequence: int,
        content: PlanContent | CandidateContent | VerdictContent,
        parent_message_ids: tuple[str, ...] = (),
    ) -> Message:
        return cls(
            message_id=message_id,
            run_id=run_id,
            sender=sender,
            receiver=receiver,
            message_type=content.kind,
            sequence=sequence,
            content=content,
            parent_message_ids=tuple(parent_message_ids),
            content_hash=content_hash(content),
        )

    def derive(
        self,
        content: PlanContent | CandidateContent | VerdictContent,
        *,
        message_id: str,
        run_id: str,
    ) -> Message:
        """A new message replacing this one on the same edge; the original is untouched."""
        if content.kind != self.message_type:
            raise ValueError("derived message must keep the original message type")
        if message_id == self.message_id:
            raise ValueError("derived message needs a new message_id")
        return Message.create(
            message_id=message_id,
            run_id=run_id,
            sender=self.sender,
            receiver=self.receiver,
            sequence=self.sequence,
            content=content,
            parent_message_ids=(self.message_id,),
        )
