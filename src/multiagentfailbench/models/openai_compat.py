"""OpenAI-compatible chat-completions client (vLLM).

Design rules:
- No semantic retries. Transport retries default to 0; when enabled they apply only to connection
  errors and HTTP 5xx, and the attempt count is returned and logged.
- Usage is taken from the server's `usage` field. If it is missing, usage is `unavailable`;
  token counts are never estimated here.
"""

from __future__ import annotations

import re
import time
from typing import Any

import httpx

from multiagentfailbench.models.client import (
    ChatMessage,
    FinishReason,
    ModelResponse,
    SamplingConfig,
)
from multiagentfailbench.models.errors import RETRYABLE_KINDS, ModelError
from multiagentfailbench.schemas.result import Usage

_CONTEXT_LENGTH_RE = re.compile(
    r"(maximum context length|context length|context_length_exceeded|too many tokens)", re.I
)
_FINISH_REASONS: set[str] = {"stop", "length", "tool_calls", "content_filter"}


class OpenAICompatClient:
    def __init__(
        self,
        *,
        base_url: str,
        model_id: str,
        api_key: str | None = None,
        timeout_s: float = 120.0,
        transport_retries: int = 0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if transport_retries < 0:
            raise ValueError("transport_retries must be >= 0")
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.model_id = model_id
        self.transport_retries = transport_retries
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(timeout_s),
            headers=headers,
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    def _body(self, messages: list[ChatMessage], sampling: SamplingConfig) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.model_id,
            "messages": [m.model_dump() for m in messages],
            "temperature": sampling.temperature,
            "top_p": sampling.top_p,
            "max_tokens": sampling.max_tokens,
        }
        if sampling.seed is not None:
            body["seed"] = sampling.seed
        if sampling.top_k is not None:
            body["top_k"] = sampling.top_k
        if sampling.repetition_penalty is not None:
            body["repetition_penalty"] = sampling.repetition_penalty
        if sampling.stop:
            body["stop"] = list(sampling.stop)
        if sampling.response_format is not None:
            body["response_format"] = sampling.response_format
        return body

    async def generate(
        self, messages: list[ChatMessage], sampling: SamplingConfig, request_id: str
    ) -> ModelResponse:
        body = self._body(messages, sampling)
        attempts = 0
        while True:
            attempts += 1
            t0 = time.perf_counter()
            err: ModelError
            try:
                resp = await self._http.post(
                    "/chat/completions", json=body, headers={"X-Request-Id": request_id}
                )
            except httpx.TimeoutException as e:
                err = ModelError("timeout", repr(e), request_id=request_id)
            except httpx.TransportError as e:
                err = ModelError("connection", repr(e), request_id=request_id)
            else:
                latency_ms = (time.perf_counter() - t0) * 1000.0
                if resp.status_code >= 500:
                    err = ModelError(
                        "http_5xx", resp.text, request_id=request_id, status_code=resp.status_code
                    )
                elif resp.status_code >= 400:
                    kind = "context_length" if _CONTEXT_LENGTH_RE.search(resp.text) else "http_4xx"
                    err = ModelError(
                        kind, resp.text, request_id=request_id, status_code=resp.status_code
                    )
                else:
                    return self._parse(resp, request_id, latency_ms, attempts)
            if err.kind in RETRYABLE_KINDS and attempts <= self.transport_retries:
                continue
            err.attempts = attempts
            raise err

    def _parse(
        self, resp: httpx.Response, request_id: str, latency_ms: float, attempts: int
    ) -> ModelResponse:
        def malformed(msg: str) -> ModelError:
            return ModelError(
                "malformed_response",
                msg,
                request_id=request_id,
                status_code=resp.status_code,
                attempts=attempts,
            )

        try:
            data = resp.json()
        except ValueError as e:
            raise malformed(f"response is not JSON: {e}") from None
        if not isinstance(data, dict):
            raise malformed("response JSON is not an object")
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise malformed("response has no choices")
        message = choices[0].get("message")
        text = message.get("content") if isinstance(message, dict) else None
        if not isinstance(text, str):
            raise malformed("choice has no string message content")
        if not text.strip():
            raise ModelError(
                "empty_output",
                "model returned empty content",
                request_id=request_id,
                status_code=resp.status_code,
                attempts=attempts,
            )
        fr = choices[0].get("finish_reason")
        finish: FinishReason = fr if fr in _FINISH_REASONS else "unknown"  # type: ignore[assignment]

        raw_usage = data.get("usage")
        if (
            isinstance(raw_usage, dict)
            and isinstance(raw_usage.get("prompt_tokens"), int)
            and isinstance(raw_usage.get("completion_tokens"), int)
        ):
            usage = Usage(
                input_tokens=raw_usage["prompt_tokens"],
                output_tokens=raw_usage["completion_tokens"],
                source="server_reported",
            )
        else:
            usage = Usage(source="unavailable")

        return ModelResponse(
            request_id=request_id,
            model_id=str(data.get("model", self.model_id)),
            text=text,
            finish_reason=finish,
            usage=usage,
            latency_ms=latency_ms,
            transport_attempts=attempts,
            raw=data,
        )
