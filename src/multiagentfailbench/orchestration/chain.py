"""Chain topology: agents run in a fixed order, and each message goes to the next agent.

`run` executes a fresh workflow. `resume_from` is the counterfactual-replay hook: it reuses a
stored trace's upstream messages verbatim, optionally transforms one message on its edge, and
executes only the downstream agents.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from multiagentfailbench.agents.base import AgentSpec, ParseFailure
from multiagentfailbench.canonical import content_hash, derive_seed
from multiagentfailbench.models.client import (
    ModelClient,
    ModelResponse,
    SamplingConfig,
    make_request_id,
)
from multiagentfailbench.models.errors import ModelError
from multiagentfailbench.orchestration.termination import BudgetTracker, Limits, Terminate
from multiagentfailbench.schemas.common import Role
from multiagentfailbench.schemas.message import (
    CandidateContent,
    Message,
    MessageContent,
    PlanContent,
    VerdictContent,
)
from multiagentfailbench.schemas.result import TerminationReason, UsageTotals
from multiagentfailbench.schemas.task import Task
from multiagentfailbench.tracing.reader import Trace
from multiagentfailbench.tracing.writer import TraceRecorder

# Transform for replay. It receives the original message and returns replacement content.
MessageTransform = Callable[[Message], MessageContent]
# Reference-free answer normalizer used for voting (e.g. self-consistency). Injected by the
# runner; orchestration never imports the evaluators package.
AnswerKey = Callable[[str], str | None]
RejectPolicy = Literal["no_answer", "fallback_candidate"]
VerifierDecision = Literal["accept", "reject", "revise"]


@dataclass
class RunContext:
    run_id: str
    task: Task
    condition_id: str
    repetition: int
    config_hash: str
    client: ModelClient
    sampling: SamplingConfig
    limits: Limits
    recorder: TraceRecorder
    answer_key: AnswerKey | None = None
    output_policy: str = "strict_json"
    # Protocol v2 context-visibility policy: role -> the task view that role sees (default: the
    # full task). Only the TASK section of that role's context changes; the task, its reference
    # and every other agent are untouched.
    task_views: dict[Role, Task] | None = None
    context_policy: str | None = None


@dataclass
class WorkflowOutcome:
    termination_reason: TerminationReason
    termination_detail: str
    final_answer: str | None
    agent_calls: int
    usage: UsageTotals
    latency_ms: float
    messages: list[Message] = field(default_factory=list)
    # Last candidate produced before any verdict, and the verifier's decision (if one ran).
    candidate_answer: str | None = None
    verifier_decision: VerifierDecision | None = None


def call_sampling(ctx: RunContext, role: Role, position: int) -> SamplingConfig:
    if ctx.sampling.seed is None:
        return ctx.sampling
    # The seed depends only on (run seed, role, position). Paired branches that share a run seed
    # therefore send matched seeds to each downstream agent.
    return ctx.sampling.model_copy(update={"seed": derive_seed(ctx.sampling.seed, role, position)})


async def invoke_agent(
    ctx: RunContext,
    tracker: BudgetTracker,
    agent: AgentSpec,
    position: int,
    inbox: Sequence[Message],
) -> tuple[ModelResponse, PlanContent | CandidateContent | VerdictContent | ParseFailure]:
    """One budgeted model call with full tracing. Raises Terminate on budget or model errors.

    Parse failures are returned, not raised: the caller decides whether they end the run.
    """
    rec = ctx.recorder
    tracker.before_agent_call()
    request_id = make_request_id(ctx.run_id, ctx.task.task_id, agent.role, position)
    sampling = call_sampling(ctx, agent.role, position)
    if ctx.output_policy == "server_json_schema":
        sampling = sampling.model_copy(update={"response_format": agent.response_format()})
    view = (ctx.task_views or {}).get(agent.role)
    chat = agent.build_context(view if view is not None else ctx.task, inbox)
    payload = {
        "request_id": request_id,
        "position": position,
        "prompt_version": agent.prompt_version,
        "prompt_hash": agent.prompt_hash,
        "input_message_ids": [m.message_id for m in inbox],
        "sampling": sampling,
        "context": chat,
    }
    if view is not None:  # absent in every pre-v2 trace
        payload["task_view_hash"] = content_hash(view)
    rec.emit("agent_invocation", payload, agent_role=agent.role)
    try:
        resp = await asyncio.wait_for(
            ctx.client.generate(chat, sampling, request_id),
            timeout=max(tracker.remaining_s(), 0.0),
        )
    except TimeoutError:
        rec.emit(
            "model_error", {"kind": "run_deadline", "request_id": request_id}, agent_role=agent.role
        )
        raise Terminate("timeout", "run deadline hit during model call") from None
    except ModelError as e:
        rec.emit("model_error", e.to_payload(), agent_role=agent.role)
        raise Terminate(
            "timeout" if e.kind == "timeout" else "model_failure", f"{agent.role}: {e.kind}"
        ) from None
    rec.emit(
        "model_response",
        {
            "request_id": request_id,
            "model_id": resp.model_id,
            "text": resp.text,
            "finish_reason": resp.finish_reason,
            "usage": resp.usage,
            "latency_ms": resp.latency_ms,
            "transport_attempts": resp.transport_attempts,
        },
        agent_role=agent.role,
    )
    return resp, agent.parse(resp.text)


class ChainWorkflow:
    topology = "chain"

    def __init__(
        self, agents: Sequence[AgentSpec], reject_policy: RejectPolicy = "no_answer"
    ) -> None:
        if not agents:
            raise ValueError("chain needs at least one agent")
        roles = [a.role for a in agents]
        if len(set(roles)) != len(roles):
            raise ValueError(f"duplicate roles in chain: {roles}")
        produced: set[str] = set()
        for a in agents:
            missing = set(a.visible_message_types) - produced
            if missing:
                raise ValueError(f"agent {a.role!r} needs {sorted(missing)} from an upstream agent")
            produced.add(a.output_type)
        if agents[-1].output_type not in ("candidate", "verdict"):
            raise ValueError("last agent must produce a candidate or verdict")
        if reject_policy != "no_answer" and agents[-1].output_type != "verdict":
            raise ValueError("a reject policy needs a verifier as the last agent")
        self.agents = list(agents)
        self.reject_policy: RejectPolicy = reject_policy

    @property
    def roles(self) -> list[Role]:
        return [a.role for a in self.agents]

    # ---------------------------------------------------------------- public entry points
    async def run(self, ctx: RunContext) -> WorkflowOutcome:
        ctx.recorder.emit("run_start", self._run_start_payload(ctx))
        return await self._execute(ctx, start=0, prior=[])

    async def resume_from(
        self,
        ctx: RunContext,
        source: Trace,
        at_message_id: str,
        transform: MessageTransform | None = None,
        transform_name: str = "identity",
    ) -> WorkflowOutcome:
        msgs = source.messages()
        idx = next((i for i, m in enumerate(msgs) if m.message_id == at_message_id), None)
        if idx is None:
            raise KeyError(f"message {at_message_id!r} not in trace {source.run_id}")
        target = msgs[idx]
        if target.receiver not in self.roles:
            raise ValueError(f"receiver {target.receiver!r} is not in this chain")
        start = self.roles.index(target.receiver)
        if start == 0 or self.roles[start - 1] != target.sender:
            raise ValueError("replay edge does not match this chain's topology")

        rec = ctx.recorder
        rec.emit(
            "run_start",
            {
                **self._run_start_payload(ctx),
                "replay_of": source.run_id,
                "replay_at_message_id": at_message_id,
                "transform": transform_name,
            },
        )
        upstream = msgs[:idx]
        for m in upstream:  # replayed verbatim: same IDs, same hashes
            rec.emit("message_created", {"message": m, "replayed": True}, agent_role=m.sender)

        if transform is None:
            delivered = target
            rec.emit(
                "message_created", {"message": target, "replayed": True}, agent_role=target.sender
            )
        else:
            new_content = transform(target)
            delivered = target.derive(
                new_content, message_id=f"{ctx.run_id}.m{idx:03d}x", run_id=ctx.run_id
            )
            # Injection metadata lives only in the trace, never in agent-visible content.
            rec.emit(
                "fault_injected",
                {
                    "transform": transform_name,
                    "original_message_id": target.message_id,
                    "delivered_message_id": delivered.message_id,
                    "original_hash": target.content_hash,
                    "delivered_hash": delivered.content_hash,
                    "content_changed": target.content_hash != delivered.content_hash,
                },
                agent_role="orchestrator",
            )
            rec.emit("message_created", {"message": delivered}, agent_role=target.sender)
        rec.emit(
            "message_delivered",
            {"message_id": delivered.message_id, "receiver": delivered.receiver},
            agent_role="orchestrator",
        )
        return await self._execute(ctx, start=start, prior=[*upstream, delivered])

    # ---------------------------------------------------------------- internals
    def _run_start_payload(self, ctx: RunContext) -> dict:
        extra = {}
        if ctx.task_views:
            extra = {
                "context_policy": ctx.context_policy,
                "task_views": {r: content_hash(t) for r, t in sorted(ctx.task_views.items())},
            }
        return {
            **extra,
            "condition_id": ctx.condition_id,
            "repetition": ctx.repetition,
            "topology": self.topology,
            "roles": self.roles,
            "verifier_reject_policy": self.reject_policy,
            "prompts": {
                a.role: {"version": a.prompt_version, "hash": a.prompt_hash} for a in self.agents
            },
            "sampling": ctx.sampling,
            "limits": ctx.limits,
            "model_id": ctx.client.model_id,
            "task_hash": content_hash(ctx.task),
        }

    async def _execute(self, ctx: RunContext, start: int, prior: list[Message]) -> WorkflowOutcome:
        rec = ctx.recorder
        tracker = BudgetTracker(ctx.limits)
        t0 = time.monotonic()
        usage = UsageTotals()
        messages = list(prior)
        reason: TerminationReason
        detail = ""
        final: str | None = None
        try:
            for pos in range(start, len(self.agents)):
                agent = self.agents[pos]
                receiver: Role = (
                    self.agents[pos + 1].role if pos + 1 < len(self.agents) else "orchestrator"
                )
                inbox = [m for m in messages if m.receiver == agent.role]
                resp, parsed = await invoke_agent(ctx, tracker, agent, pos, inbox)
                usage = usage.add(resp.usage)
                if isinstance(parsed, ParseFailure):
                    raise Terminate(
                        "invalid_output",
                        f"{agent.role}: {parsed.reason} (finish_reason={resp.finish_reason})",
                    )
                msg = Message.create(
                    message_id=f"{ctx.run_id}.m{len(messages):03d}",
                    run_id=ctx.run_id,
                    sender=agent.role,
                    receiver=receiver,
                    sequence=len(messages),
                    content=parsed,
                    parent_message_ids=tuple(m.message_id for m in inbox),
                )
                rec.emit("message_created", {"message": msg}, agent_role=agent.role)
                messages.append(msg)
                if receiver != "orchestrator":
                    rec.emit(
                        "message_delivered",
                        {"message_id": msg.message_id, "receiver": receiver},
                        agent_role="orchestrator",
                    )
                rec.emit("budget_update", tracker.snapshot(), agent_role="orchestrator")
            final, reason, detail = self._final_answer(messages)
        except Terminate as t:
            reason, detail = t.reason, t.detail
        except Exception as e:  # noqa: BLE001 - every run must end in a recorded terminal state
            reason, detail = "infrastructure_error", repr(e)[:2000]
        latency_ms = (time.monotonic() - t0) * 1000.0
        cands = [m.content for m in messages if isinstance(m.content, CandidateContent)]
        verdicts = [m.content for m in messages if isinstance(m.content, VerdictContent)]
        candidate = cands[-1].answer if cands else None
        decision = verdicts[-1].decision if verdicts else None
        rec.emit(
            "termination",
            {
                "reason": reason,
                "detail": detail,
                "final_answer": final,
                "agent_calls": tracker.agent_calls,
                "latency_ms": latency_ms,
                "usage": usage,
            },
            agent_role="orchestrator",
        )
        return WorkflowOutcome(
            reason,
            detail,
            final,
            tracker.agent_calls,
            usage,
            latency_ms,
            messages,
            candidate_answer=candidate,
            verifier_decision=decision,
        )

    def _final_answer(self, messages: list[Message]) -> tuple[str | None, TerminationReason, str]:
        last = messages[-1].content
        if isinstance(last, CandidateContent):
            return last.answer, "completed", ""
        assert isinstance(last, VerdictContent)
        if last.decision == "revise":
            return last.answer, "completed", "verifier revised the candidate"
        candidates = [m.content for m in messages if isinstance(m.content, CandidateContent)]
        if not candidates:
            raise Terminate("invalid_output", f"verifier decided {last.decision} with no candidate")
        if last.decision == "reject":
            if self.reject_policy == "fallback_candidate":
                fallback = "verifier rejected; fell back to candidate"
                return candidates[-1].answer, "completed", fallback
            return None, "rejected", "verifier rejected the candidate"
        return candidates[-1].answer, "completed", ""
