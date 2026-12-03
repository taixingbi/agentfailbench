"""Adaptive Multi-Tier Verification (AMTV): a research reference architecture (P11, D-062).

Not a production-validated system. Components are small, explicit interfaces so the same
controller runs on live endpoints or on replayed, logged candidate pools (controlled replay):

    CandidateGenerator -> LightVerifier/DisagreementDetector -> RiskEstimator
    -> RecoveryController (with BudgetManager, StrongVerifier, CandidateSelector)
    -> final answer; FailureInjector mutates message copies; TraceRecorder logs every step.

Invariants (checked by tests):
- the verifier never writes an answer; the controller only selects existing candidates or
  abstains;
- candidate A is preserved: no component mutates a Candidate in place (frozen dataclass);
- independent candidates are generated from the task alone (never see A);
- the controller never receives ground truth, references, fault labels, severities or outcomes.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

Action = Literal[
    "RETURN_EXECUTOR",
    "RETURN_RESAMPLE",
    "ESCALATE_TO_STRONG_VERIFIER",
    "REQUEST_THIRD_SAMPLE",
    "REVERT_TO_EXECUTOR",
    "ABSTAIN",
    "STOP",
]


@dataclass(frozen=True)
class Candidate:
    """An independently generated answer. Immutable: copies are mutated, never the original."""

    cid: str
    source: str  # e.g. "executor", "resample:1"
    answer: str | None
    key: str | None  # reference-free answer key (domain normalization)
    view: dict  # agent-visible content (reasoning, intermediate, answer)
    calls: int = 0
    in_tokens: int = 0
    out_tokens: int = 0
    latency_ms: float = 0.0


@dataclass(frozen=True)
class SVResult:
    """Strong-verifier outcome for an ordered or order-aggregated pair (selection only)."""

    variant: str
    selection: Literal["first", "second", "abstain", "unresolved"]
    score_delta: float | None  # SV2: E[s_first] - E[s_second] averaged over orders
    calls: int
    in_tokens: int = 0
    out_tokens: int = 0
    latency_ms: float = 0.0
    detail: dict = field(default_factory=dict)


# --------------------------------------------------------------------------- interfaces
class CandidateGenerator(Protocol):
    def generate(self, task_id: str, slot: str) -> Candidate: ...


class StrongVerifier(Protocol):
    def compare(self, task_id: str, first: Candidate, second: Candidate) -> SVResult: ...


class RiskEstimator(Protocol):
    def risk(self, a: Candidate, b: Candidate) -> float: ...


class DisagreementDetector:
    """Answer-key comparison (numeric normalization for math, SQuAD normalization for QA).
    A QA key mismatch where one key contains the other is flagged `possible_paraphrase`."""

    def __init__(self, domain: str) -> None:
        self.domain = domain

    def agree(self, a: Candidate, b: Candidate) -> bool:
        return a.key is not None and a.key == b.key

    def possible_paraphrase(self, a: Candidate, b: Candidate) -> bool:
        if self.domain != "qa" or a.key is None or b.key is None or a.key == b.key:
            return False
        return a.key in b.key or b.key in a.key


class LightVerifier:
    """Independent same-model (or cross-model) resample + disagreement detection."""

    def __init__(self, generator: CandidateGenerator, detector: DisagreementDetector) -> None:
        self.generator = generator
        self.detector = detector

    def check(self, task_id: str, a: Candidate, slot: str = "resample:1") -> tuple[Candidate, bool]:
        b = self.generator.generate(task_id, slot)  # generated from the task alone
        return b, self.detector.agree(a, b)


class RuleRisk:
    """Default risk: disagreement = 1, agreement = 0 (no learned component)."""

    def __init__(self, detector: DisagreementDetector) -> None:
        self.detector = detector

    def risk(self, a: Candidate, b: Candidate) -> float:
        return 0.0 if self.detector.agree(a, b) else 1.0


class BudgetManager:
    """Hard cap on additional calls beyond the base candidate cost; tracks tokens and latency."""

    def __init__(self, extra_calls: int) -> None:
        self.cap = extra_calls
        self.used = 0
        self.in_tokens = 0
        self.out_tokens = 0
        self.latency_ms = 0.0

    def can_afford(self, calls: int) -> bool:
        return self.used + calls <= self.cap

    def charge(self, calls: int, i: int = 0, o: int = 0, lat: float = 0.0) -> None:
        if not self.can_afford(calls):
            raise RuntimeError("budget exceeded")  # hard enforcement
        self.used += calls
        self.in_tokens += i
        self.out_tokens += o
        self.latency_ms += lat

    @property
    def remaining(self) -> int:
        return self.cap - self.used


class CandidateSelector:
    """Majority by answer key over existing candidates; deterministic tie handling."""

    @staticmethod
    def majority(cands: Sequence[Candidate], prefer: Candidate | None = None) -> Candidate | None:
        keys = [c.key for c in cands if c.key is not None]
        if not keys:
            return prefer or (cands[0] if cands else None)
        cnt = Counter(keys)
        top, n = cnt.most_common(1)[0]
        if n == 1 or list(cnt.values()).count(n) > 1:  # all differ, or tie for the top
            return prefer or cands[0]
        return next(c for c in cands if c.key == top)


class TraceRecorder:
    """Append-only, hash-chained JSONL trace of controller decisions."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.events: list[dict] = []
        self.head = "0" * 64

    def emit(self, kind: str, **payload) -> None:
        ev = {"seq": len(self.events), "kind": kind, "prev": self.head, **payload}
        self.head = hashlib.sha256(json.dumps(ev, sort_keys=True, default=str).encode()).hexdigest()
        ev["hash"] = self.head
        self.events.append(ev)
        if self.path is not None:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(ev, sort_keys=True, default=str) + "\n")


class FailureInjector:
    """Mutates a COPY of a message for one consumer (L3) or simulates a control-plane flip (L4).

    Semantic mutations come from the frozen protocol-v2 operators (planned, validated deltas are
    supplied by the injection manifest); this class never touches preserved originals.
    """

    @staticmethod
    def copy_with_view(c: Candidate, view: dict, key: str | None, answer: str | None) -> Candidate:
        return Candidate(
            cid=c.cid + "+mut", source=c.source, answer=answer, key=key, view=view, calls=0
        )

    @staticmethod
    def flip_decision(r: SVResult) -> SVResult:  # L4 control-plane simulation (labelled)
        flip = {"first": "second", "second": "first"}.get(r.selection, r.selection)
        return SVResult(
            r.variant,
            flip,
            None if r.score_delta is None else -r.score_delta,
            r.calls,
            r.in_tokens,
            r.out_tokens,
            r.latency_ms,
            {"l4_flipped": True},
        )


@dataclass
class Decision:
    final: Candidate | None
    action_path: list[str]
    extra_calls: int
    in_tokens: int
    out_tokens: int
    latency_ms: float
    escalated: bool
    unresolved: bool
    abstained: bool


class RecoveryController:
    """Deterministic AMTV policy (docs/p11_protocol.md §6).

    Inputs: candidate A (preserved), a generator for independent candidates, an optional strong
    verifier, a budget and the frozen threshold. No ground truth / labels / outcomes are accepted.
    """

    def __init__(
        self,
        detector: DisagreementDetector,
        generator: CandidateGenerator,
        strong: StrongVerifier | None,
        tau: float = 0.0,
        allow_abstain: bool = False,
        recorder: TraceRecorder | None = None,
        sv_filter: Callable[[Candidate], Candidate] | None = None,  # L3 copy mutation hook
    ) -> None:
        self.det = detector
        self.gen = generator
        self.sv = strong
        self.tau = tau
        self.allow_abstain = allow_abstain
        self.rec = recorder or TraceRecorder()
        self.sv_filter = sv_filter

    def run(
        self,
        task_id: str,
        a: Candidate,
        budget: BudgetManager,
        resample_slots: Sequence[str] = ("resample:1", "resample:2"),
    ) -> Decision:
        path: list[str] = []
        self.rec.emit("start", task=task_id, a=a.cid, budget=budget.cap)
        if not budget.can_afford(1):
            path.append("RETURN_EXECUTOR")
            return self._done(a, path, budget, False, False, False)
        b = self.gen.generate(task_id, resample_slots[0])
        budget.charge(b.calls, b.in_tokens, b.out_tokens, b.latency_ms)
        self.rec.emit("light", b=b.cid, agree=self.det.agree(a, b))
        if self.det.agree(a, b):
            path.append("RETURN_EXECUTOR")
            return self._done(a, path, budget, False, False, False)
        escalated = False
        sv_pref: Candidate | None = None
        if self.sv is not None and budget.can_afford(self._sv_cost()):
            escalated = True
            path.append("ESCALATE_TO_STRONG_VERIFIER")
            a_for_sv = self.sv_filter(a) if self.sv_filter else a  # copy only; A preserved
            r = self.sv.compare(task_id, a_for_sv, b)
            budget.charge(r.calls, r.in_tokens, r.out_tokens, r.latency_ms)
            self.rec.emit("strong", selection=r.selection, delta=r.score_delta)
            resolved = r.selection in ("first", "second") and (
                r.score_delta is None or abs(r.score_delta) >= self.tau
            )
            if r.selection in ("first", "second"):
                sv_pref = a if r.selection == "first" else b
            if resolved:
                path.append("RETURN_EXECUTOR" if sv_pref is a else "RETURN_RESAMPLE")
                return self._done(sv_pref, path, budget, escalated, False, False)
        if budget.can_afford(1) and len(resample_slots) > 1:
            path.append("REQUEST_THIRD_SAMPLE")
            c = self.gen.generate(task_id, resample_slots[1])
            budget.charge(c.calls, c.in_tokens, c.out_tokens, c.latency_ms)
            pool = [a, b, c]
            keys = Counter(x.key for x in pool if x.key is not None)
            if keys and keys.most_common(1)[0][1] >= 2:
                win = CandidateSelector.majority(pool, prefer=a)
                path.append("RETURN_EXECUTOR" if win is a else "RETURN_RESAMPLE")
                return self._done(win, path, budget, escalated, False, False)
            unresolved = True
        else:
            unresolved = True
        if self.allow_abstain and unresolved and sv_pref is None:
            path.append("ABSTAIN")
            return self._done(None, path, budget, escalated, True, True)
        final = sv_pref or a
        path.append("REVERT_TO_EXECUTOR" if final is a else "RETURN_RESAMPLE")
        return self._done(final, path, budget, escalated, unresolved, False)

    def _sv_cost(self) -> int:
        return int(getattr(self.sv, "calls_per_compare", 2))

    def _done(self, final, path, budget, escalated, unresolved, abstained) -> Decision:
        path.append("STOP")
        self.rec.emit("stop", final=None if final is None else final.cid, path=path)
        return Decision(
            final,
            path,
            budget.used,
            budget.in_tokens,
            budget.out_tokens,
            budget.latency_ms,
            escalated,
            unresolved,
            abstained,
        )
