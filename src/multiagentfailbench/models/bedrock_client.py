"""Amazon Bedrock Converse client (P12 verifier adapter).

Implements the `ModelClient` protocol over `bedrock-runtime` Converse, following the invocation
pattern of taixingbi/bedrock-runtime `main.py` (system prompt + messages + inferenceConfig).

Integrity properties (P12 protocol §B02):
- the AWS default credential chain is used; credentials are never read, logged or stored here;
- one persistent boto3 client per model; botocore's own retries are disabled so that every
  attempt is visible to, and charged by, the `CostLedger`;
- fail-closed budget: each attempt reserves its worst-case cost before it is sent; an attempt
  that could exceed the ceiling is never sent;
- every attempt (including retries and failures) is appended to the ledger; a failed attempt
  whose usage is unknown is charged at its worst-case reservation;
- reasoning blocks are separated from final-answer text; reasoning is never parsed as a verdict;
- empty or reasoning-only replies raise `empty_output`; they are never a valid decision.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from multiagentfailbench.models.client import (
    ChatMessage,
    FinishReason,
    ModelResponse,
    SamplingConfig,
)
from multiagentfailbench.models.errors import ModelError
from multiagentfailbench.schemas.result import Usage

_STOP: dict[str, FinishReason] = {
    "end_turn": "stop",
    "stop_sequence": "stop",
    "max_tokens": "length",
    "model_context_window_exceeded": "length",
    "content_filtered": "content_filter",
    "guardrail_intervened": "content_filter",
    "tool_use": "tool_calls",
}
# Error codes worth one more attempt (with jittered backoff). Everything else fails at once.
_RETRYABLE_CODES = frozenset(
    {
        "ThrottlingException",
        "ServiceUnavailableException",
        "InternalServerException",
        "ModelNotReadyException",
        "ServiceQuotaExceededException",
    }
)
_CONTEXT_MARKERS = (
    "too long",
    "context length",
    "maximum context",
    "input is too long",
    "max tokens",
)
# Conservative characters-per-token for the pre-call reservation (over-estimates tokens).
CHARS_PER_TOKEN_RESERVE = 2.5


class BudgetExceeded(RuntimeError):
    """Raised before sending a request that could take spend or calls past the ceiling."""


@dataclass(frozen=True)
class Pricing:
    """USD per 1M tokens. `status` records how the figure was obtained (never mixed silently)."""

    input_per_m: float
    output_per_m: float
    status: str  # "verified_page" | "upper_bound_unverified"

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        return input_tokens * self.input_per_m / 1e6 + output_tokens * self.output_per_m / 1e6


class CostLedger:
    """Append-only, thread-safe, resume-safe ledger of every Bedrock attempt.

    The ledger file is the source of truth: on construction it is replayed, so a restarted run
    continues from the spend already recorded. Reservations are in memory only; an interrupted
    in-flight attempt that never got recorded is covered by the next run's re-reservation.
    """

    def __init__(self, path: Path, ceiling_usd: float, max_calls: int) -> None:
        self.path = Path(path)
        self.ceiling_usd = float(ceiling_usd)
        self.max_calls = int(max_calls)
        self._lock = threading.Lock()
        self._reserved = 0.0
        self._reserved_calls = 0
        self.spent_usd = 0.0
        self.calls = 0
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rec = json.loads(line)
                    self.spent_usd += float(rec["charged_usd"])
                    self.calls += 1

    def reserve(self, usd: float) -> None:
        with self._lock:
            if self.calls + self._reserved_calls + 1 > self.max_calls:
                raise BudgetExceeded(f"call ceiling {self.max_calls} reached")
            if self.spent_usd + self._reserved + usd > self.ceiling_usd:
                raise BudgetExceeded(
                    f"spend ceiling ${self.ceiling_usd:.2f}: spent ${self.spent_usd:.4f} + "
                    f"reserved ${self._reserved:.4f} + this ${usd:.4f}"
                )
            self._reserved += usd
            self._reserved_calls += 1

    def settle(self, reserved_usd: float, record: dict[str, Any]) -> None:
        with self._lock:
            self._reserved -= reserved_usd
            self._reserved_calls -= 1
            self.spent_usd += float(record["charged_usd"])
            self.calls += 1
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, sort_keys=True) + "\n")
                f.flush()
                os.fsync(f.fileno())

    @property
    def remaining_usd(self) -> float:
        return self.ceiling_usd - self.spent_usd


def _make_boto_client(region: str, timeout_s: float) -> Any:
    import boto3  # optional dependency: `uv sync --extra bedrock`
    from botocore.config import Config

    cfg = Config(
        region_name=region,
        read_timeout=timeout_s,
        connect_timeout=10,
        retries={"max_attempts": 1, "mode": "standard"},  # 1 = no botocore retries
    )
    return boto3.client("bedrock-runtime", config=cfg)


class BedrockConverseClient:
    def __init__(
        self,
        model_id: str,
        *,
        pricing: Pricing,
        ledger: CostLedger,
        region: str = "us-east-1",
        max_concurrency: int = 2,
        timeout_s: float = 120.0,
        max_retries: int = 2,
        backoff_base_s: float = 2.0,
        send_temperature: bool = True,
        send_top_p: bool = False,
        additional_fields: dict[str, Any] | None = None,
        tag: str = "",
        boto_client: Any | None = None,
        sleep: Any = None,
    ) -> None:
        self.model_id = model_id
        self.region = region
        self.pricing = pricing
        self.ledger = ledger
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.backoff_base_s = backoff_base_s
        self.send_temperature = send_temperature
        self.send_top_p = send_top_p
        self.additional_fields = additional_fields
        self.tag = tag
        self._sem = asyncio.Semaphore(max_concurrency)
        self._client = boto_client or _make_boto_client(region, timeout_s)
        self._sleep = sleep or asyncio.sleep

    async def aclose(self) -> None:
        return None

    # --- request -------------------------------------------------------------------------
    def build_request(
        self, messages: list[ChatMessage], sampling: SamplingConfig
    ) -> dict[str, Any]:
        system = [{"text": m.content} for m in messages if m.role == "system"]
        convo = [
            {"role": m.role, "content": [{"text": m.content}]}
            for m in messages
            if m.role != "system"
        ]
        if not convo or convo[0]["role"] != "user":
            raise ValueError("Converse needs at least one message and must start with a user turn")
        inf: dict[str, Any] = {"maxTokens": sampling.max_tokens}
        if self.send_temperature:
            inf["temperature"] = sampling.temperature
        if self.send_top_p:
            inf["topP"] = sampling.top_p
        if sampling.stop:
            inf["stopSequences"] = list(sampling.stop)
        req: dict[str, Any] = {"modelId": self.model_id, "messages": convo, "inferenceConfig": inf}
        if system:
            req["system"] = system
        if self.additional_fields:
            req["additionalModelRequestFields"] = self.additional_fields
        return req

    def worst_case_usd(self, req: dict[str, Any]) -> float:
        chars = sum(len(b["text"]) for b in req.get("system", []))
        chars += sum(len(c["text"]) for m in req["messages"] for c in m["content"])
        in_tok = int(chars / CHARS_PER_TOKEN_RESERVE) + 64
        return self.pricing.cost(in_tok, req["inferenceConfig"]["maxTokens"])

    # --- call ----------------------------------------------------------------------------
    async def generate(
        self, messages: list[ChatMessage], sampling: SamplingConfig, request_id: str
    ) -> ModelResponse:
        req = self.build_request(messages, sampling)
        reserve = self.worst_case_usd(req)
        attempts = 0
        async with self._sem:
            while True:
                attempts += 1
                self.ledger.reserve(reserve)  # raises BudgetExceeded before any send
                t0 = time.perf_counter()
                started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                err: ModelError | None = None
                resp: dict[str, Any] | None = None
                code = None
                try:
                    resp = await asyncio.to_thread(self._client.converse, **req)
                except Exception as e:  # noqa: BLE001  classified below; never swallowed
                    err, code = self._classify(e, request_id)
                wall_ms = (time.perf_counter() - t0) * 1000.0
                record: dict[str, Any] = {
                    "ts_utc": started,
                    "tag": self.tag,
                    "model_id": self.model_id,
                    "request_id": request_id,
                    "attempt": attempts,
                    "wall_ms": round(wall_ms, 1),
                    "reserved_usd": reserve,
                    "price_status": self.pricing.status,
                }
                if err is not None:
                    # usage unknown for a failed attempt: charge the worst case (conservative)
                    record.update(
                        ok=False, error_kind=err.kind, error_code=code, charged_usd=reserve
                    )
                    self.ledger.settle(reserve, record)
                    if code in _RETRYABLE_CODES and attempts <= self.max_retries:
                        await self._sleep(
                            self.backoff_base_s * (2 ** (attempts - 1)) * random.uniform(0.5, 1.5)
                        )
                        continue
                    err.attempts = attempts
                    raise err
                assert resp is not None
                try:
                    out = self._parse(resp, request_id, wall_ms, attempts)
                except ModelError as perr:
                    record.update(self._usage_fields(resp), ok=False, error_kind=perr.kind)
                    record["charged_usd"] = self._charge(resp, reserve)
                    self.ledger.settle(reserve, record)
                    raise
                record.update(self._usage_fields(resp), ok=True, error_kind=None)
                record["charged_usd"] = self._charge(resp, reserve)
                record["aws_request_id"] = out.raw.get("aws_request_id")
                record["stop_reason"] = out.raw.get("stop_reason")
                self.ledger.settle(reserve, record)
                return out

    # --- helpers -------------------------------------------------------------------------
    @staticmethod
    def _usage_fields(resp: dict[str, Any]) -> dict[str, Any]:
        u = resp.get("usage") or {}
        m = resp.get("metrics") or {}
        return {
            "input_tokens": u.get("inputTokens"),
            "output_tokens": u.get("outputTokens"),
            # Converse does not report reasoning tokens separately for these models; the
            # count stays inside outputTokens (billed as output). Recorded as unavailable.
            "reasoning_tokens": u.get("reasoningTokens"),
            "server_latency_ms": m.get("latencyMs"),
            "aws_request_id": (resp.get("ResponseMetadata") or {}).get("RequestId"),
        }

    def _charge(self, resp: dict[str, Any], reserve: float) -> float:
        u = resp.get("usage") or {}
        if isinstance(u.get("inputTokens"), int) and isinstance(u.get("outputTokens"), int):
            return round(self.pricing.cost(u["inputTokens"], u["outputTokens"]), 8)
        return reserve

    def _classify(self, e: Exception, request_id: str) -> tuple[ModelError, str | None]:
        try:
            from botocore.exceptions import (
                ClientError,
                ConnectTimeoutError,
                EndpointConnectionError,
                ReadTimeoutError,
            )
        except ImportError:  # pragma: no cover
            return ModelError("connection", repr(e), request_id=request_id), None
        if isinstance(e, ReadTimeoutError | ConnectTimeoutError):
            return ModelError("timeout", type(e).__name__, request_id=request_id), "Timeout"
        if isinstance(e, EndpointConnectionError):
            return ModelError("connection", type(e).__name__, request_id=request_id), "Connection"
        if isinstance(e, ClientError):
            code = e.response.get("Error", {}).get("Code", "Unknown")
            msg = str(e.response.get("Error", {}).get("Message", ""))[:500]
            status = e.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code == "ValidationException" and any(k in msg.lower() for k in _CONTEXT_MARKERS):
                kind = "context_length"
            elif (status is not None and status >= 500) or code in (
                "InternalServerException",
                "ServiceUnavailableException",
                "ModelNotReadyException",
            ):
                kind = "http_5xx"
            else:
                kind = "http_4xx"
            return ModelError(
                kind, f"{code}: {msg}", request_id=request_id, status_code=status
            ), code
        return ModelError("connection", repr(e)[:500], request_id=request_id), type(e).__name__

    def _parse(
        self, resp: dict[str, Any], request_id: str, wall_ms: float, attempts: int
    ) -> ModelResponse:
        def malformed(msg: str) -> ModelError:
            return ModelError("malformed_response", msg, request_id=request_id, attempts=attempts)

        try:
            blocks = resp["output"]["message"]["content"]
        except (KeyError, TypeError):
            raise malformed("response has no output.message.content") from None
        if not isinstance(blocks, list):
            raise malformed("content is not a list")
        texts: list[str] = []
        reasoning_chars = 0
        n_reasoning = 0
        for b in blocks:
            if not isinstance(b, dict):
                continue
            if "text" in b and isinstance(b["text"], str):
                texts.append(b["text"])
            elif "reasoningContent" in b:
                n_reasoning += 1
                rt = (b["reasoningContent"].get("reasoningText") or {}).get("text") or ""
                reasoning_chars += len(rt)
        text = "".join(texts)
        if not text.strip():
            raise ModelError(
                "empty_output",
                "no final-answer text block" + (" (reasoning only)" if n_reasoning else ""),
                request_id=request_id,
                attempts=attempts,
            )
        u = resp.get("usage") or {}
        if isinstance(u.get("inputTokens"), int) and isinstance(u.get("outputTokens"), int):
            usage = Usage(
                input_tokens=u["inputTokens"],
                output_tokens=u["outputTokens"],
                source="server_reported",
            )
        else:
            usage = Usage(source="unavailable")
        stop = resp.get("stopReason")
        return ModelResponse(
            request_id=request_id,
            model_id=self.model_id,
            text=text,
            finish_reason=_STOP.get(stop, "unknown"),
            usage=usage,
            latency_ms=wall_ms,
            transport_attempts=attempts,
            raw={
                "stop_reason": stop,
                "aws_request_id": (resp.get("ResponseMetadata") or {}).get("RequestId"),
                "server_latency_ms": (resp.get("metrics") or {}).get("latencyMs"),
                "reasoning_blocks": n_reasoning,
                "reasoning_chars": reasoning_chars,
                "reasoning_tokens": u.get("reasoningTokens"),
            },
        )


# --- experiment-runner integration (P12, D-074) ---------------------------------------------
APPROVAL_PATH = Path("approvals/execution/p12_bedrock_budget.json")
GEN_LEDGER_PATH = Path("results/tables/p12/ledger_gen.jsonl")


def build_bedrock_client(model: Any) -> BedrockConverseClient:
    """Build a client for a `bedrock_converse` ModelConfig. Requires the owner's approval file;
    the AWS identity type is checked against it (root only if explicitly allowed)."""
    if not APPROVAL_PATH.is_file():
        raise RuntimeError(f"no Bedrock execution approval at {APPROVAL_PATH}")
    appr = json.loads(APPROVAL_PATH.read_text(encoding="utf-8"))
    sv = dict(model.serving)
    import boto3

    arn = boto3.client("sts", region_name=sv["region"]).get_caller_identity()["Arn"]
    if arn.endswith(":root") and not appr.get("allow_root", False):
        raise RuntimeError("credential chain is root and the approval does not allow root")
    ledger = CostLedger(
        Path(os.environ.get("AFB_BEDROCK_LEDGER", GEN_LEDGER_PATH)),
        ceiling_usd=float(appr["ceiling_usd"]),
        max_calls=int(appr["max_calls"]),
    )
    return BedrockConverseClient(
        model.model_id,
        pricing=Pricing(
            float(sv["price_input_per_m"]), float(sv["price_output_per_m"]), str(sv["price_status"])
        ),
        ledger=ledger,
        region=str(sv["region"]),
        max_concurrency=int(sv.get("max_concurrency", 4)),
        timeout_s=model.request_timeout_s,
        max_retries=int(sv.get("max_retries", 2)),
        send_top_p=bool(sv.get("send_top_p", False)),
        tag=f"p12|gen|{model.name}",
    )
