"""B1 matched-budget single agent: k independent samples of the single agent plus majority vote.

The vote runs on a reference-free *answer key* (the evaluator's normalization, injected by the
runner through `RunContext.answer_key`). Without a key, answers are compared after whitespace
stripping. Rules (D-020):
  - Samples that fail to parse, or whose answer has no key (e.g. no parseable number), cast no
    vote. The run still counts every call against the budget.
  - The most frequent key wins. Ties go to the key whose first vote came earliest.
  - The final answer is the raw answer of the first sample carrying the winning key.
  - If no sample yields a key but some parsed, the first parsed answer is returned unvoted, so
    the evaluator classifies it (usually as a parse failure). If none parsed: invalid_output.
  - Model/transport errors end the run exactly as in the chain (no silent retries).
Sample i uses seed derive_seed(run_seed, "single", i), so sample 0 is seed-matched to B0's call.
"""

from __future__ import annotations

import time
from collections import Counter

from multiagentfailbench.agents.base import AgentSpec, ParseFailure
from multiagentfailbench.canonical import content_hash
from multiagentfailbench.orchestration.chain import RunContext, WorkflowOutcome, invoke_agent
from multiagentfailbench.orchestration.termination import BudgetTracker, Terminate
from multiagentfailbench.schemas.common import Role
from multiagentfailbench.schemas.message import CandidateContent, Message
from multiagentfailbench.schemas.result import TerminationReason, UsageTotals


class SelfConsistencyWorkflow:
    topology = "self_consistency"

    def __init__(self, agent: AgentSpec, samples: int) -> None:
        if agent.output_type != "candidate" or agent.visible_message_types:
            raise ValueError("self-consistency needs a standalone candidate-producing agent")
        if samples < 2:
            raise ValueError("self-consistency needs at least 2 samples")
        self.agent = agent
        self.samples = samples

    @property
    def roles(self) -> list[Role]:
        return [self.agent.role]

    async def run(self, ctx: RunContext) -> WorkflowOutcome:
        rec = ctx.recorder
        rec.emit(
            "run_start",
            {
                "condition_id": ctx.condition_id,
                "repetition": ctx.repetition,
                "topology": self.topology,
                "roles": self.roles,
                "samples": self.samples,
                "prompts": {
                    self.agent.role: {
                        "version": self.agent.prompt_version,
                        "hash": self.agent.prompt_hash,
                    }
                },
                "sampling": ctx.sampling,
                "limits": ctx.limits,
                "model_id": ctx.client.model_id,
                "task_hash": content_hash(ctx.task),
            },
        )
        tracker = BudgetTracker(ctx.limits)
        t0 = time.monotonic()
        usage = UsageTotals()
        messages: list[Message] = []
        votes: list[dict] = []
        reason: TerminationReason
        detail = ""
        final: str | None = None
        try:
            for i in range(self.samples):
                resp, parsed = await invoke_agent(ctx, tracker, self.agent, i, [])
                usage = usage.add(resp.usage)
                if isinstance(parsed, ParseFailure):
                    votes.append({"index": i, "message_id": None, "parse_failure": parsed.reason})
                    continue
                assert isinstance(parsed, CandidateContent)
                msg = Message.create(
                    message_id=f"{ctx.run_id}.m{len(messages):03d}",
                    run_id=ctx.run_id,
                    sender=self.agent.role,
                    receiver="orchestrator",
                    sequence=len(messages),
                    content=parsed,
                )
                rec.emit("message_created", {"message": msg}, agent_role=self.agent.role)
                messages.append(msg)
                key = ctx.answer_key(parsed.answer) if ctx.answer_key else parsed.answer.strip()
                votes.append({"index": i, "message_id": msg.message_id, "key": key})
                rec.emit("budget_update", tracker.snapshot(), agent_role="orchestrator")
            final, reason, detail = self._aggregate(ctx, votes, messages)
        except Terminate as t:
            reason, detail = t.reason, t.detail
        except Exception as e:  # noqa: BLE001 - every run must end in a recorded terminal state
            reason, detail = "infrastructure_error", repr(e)[:2000]
        latency_ms = (time.monotonic() - t0) * 1000.0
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
            candidate_answer=final,
        )

    def _aggregate(
        self, ctx: RunContext, votes: list[dict], messages: list[Message]
    ) -> tuple[str | None, TerminationReason, str]:
        if not messages:
            raise Terminate("invalid_output", f"all {self.samples} samples failed to parse")
        by_id = {m.message_id: m for m in messages}
        keyed = [v for v in votes if v.get("key") is not None]
        counts = Counter(v["key"] for v in keyed)
        if keyed:
            top = max(counts.values())
            winner = next(v for v in keyed if counts[v["key"]] == top)  # earliest among ties
            detail = f"majority {top}/{self.samples}"
        else:
            winner = next(v for v in votes if v.get("message_id"))
            detail = "no sample had a normalizable answer; first parsed answer returned unvoted"
        content = by_id[winner["message_id"]].content
        assert isinstance(content, CandidateContent)
        ctx.recorder.emit(
            "aggregation",
            {
                "method": "majority_vote",
                "samples": self.samples,
                "votes": votes,
                "counts": dict(counts),
                "winner_index": winner["index"],
                "winner_message_id": winner["message_id"],
                "winner_key": winner.get("key"),
                "detail": detail,
            },
            agent_role="orchestrator",
        )
        return content.answer, "completed", detail
