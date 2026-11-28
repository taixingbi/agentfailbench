from __future__ import annotations

from typing import Any, Literal

ModelErrorKind = Literal[
    "timeout",
    "connection",
    "http_4xx",
    "http_5xx",
    "malformed_response",
    "context_length",
    "empty_output",
]

MODEL_ERROR_KINDS: frozenset[str] = frozenset(ModelErrorKind.__args__)  # type: ignore[attr-defined]

# Only transport-level failures may be retried, and only when the config enables it.
# Timeouts are not retried: the server may still be computing the first request.
RETRYABLE_KINDS: frozenset[str] = frozenset({"connection", "http_5xx"})


class ModelError(Exception):
    """A classified model-call failure. It is never converted into a successful response."""

    def __init__(
        self,
        kind: ModelErrorKind,
        message: str,
        *,
        request_id: str,
        status_code: int | None = None,
        attempts: int = 1,
    ) -> None:
        if kind not in MODEL_ERROR_KINDS:
            raise ValueError(f"unknown model error kind {kind!r}")
        super().__init__(f"[{kind}] {message}")
        self.kind: ModelErrorKind = kind
        self.message = message
        self.request_id = request_id
        self.status_code = status_code
        self.attempts = attempts

    def to_payload(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "message": self.message[:2000],
            "request_id": self.request_id,
            "status_code": self.status_code,
            "attempts": self.attempts,
        }
