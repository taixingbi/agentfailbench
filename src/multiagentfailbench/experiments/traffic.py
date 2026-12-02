"""Background-traffic monitor for measured sessions (protocol v2 §1 V6).

Samples the serving engine's request counters while a session runs, in a daemon thread. Start-up
is *positive*: the first sample must succeed and show an idle engine (0 running, 0 waiting), or
`start()` raises and the session must not begin. At the end, the success-counter delta is compared
with the number of model calls the session itself made. Any surplus is unexplained traffic.

The endpoint comes from the environment at call time and is never written to disk. The log records
only counters and timestamps.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

Sample = dict[str, float]
Fetch = Callable[[], Sample]


class TrafficMonitorError(RuntimeError):
    pass


def parse_vllm_metrics(text: str) -> Sample:
    def total(name: str) -> float:
        return sum(
            float(line.rsplit(" ", 1)[1])
            for line in text.splitlines()
            if line.startswith(name + "{") or line.startswith(name + " ")
        )

    if "vllm:request_success_total" not in text:
        raise TrafficMonitorError("metrics output has no vllm:request_success_total")
    return {
        "success_total": total("vllm:request_success_total"),
        "running": total("vllm:num_requests_running"),
        "waiting": total("vllm:num_requests_waiting"),
    }


def vllm_fetch(base_url: str, timeout_s: float = 5.0) -> Fetch:
    import httpx

    root = base_url.rstrip("/").rsplit("/v1", 1)[0]

    def fetch() -> Sample:
        r = httpx.get(f"{root}/metrics", timeout=timeout_s)
        r.raise_for_status()
        return parse_vllm_metrics(r.text)

    return fetch


def mock_fetch(client) -> Fetch:
    """Counter that mirrors the mock client's own requests (validates the monitor offline)."""
    return lambda: {"success_total": float(len(client.requests)), "running": 0.0, "waiting": 0.0}


class TrafficMonitor:
    def __init__(self, fetch: Fetch, log_path: Path, interval_s: float = 15.0) -> None:
        self.fetch = fetch
        self.log_path = log_path
        self.interval_s = interval_s
        self.samples: list[dict] = []
        self.errors = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _record(self, s: Sample) -> None:
        row = {"utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), **s}
        self.samples.append(row)
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, sort_keys=True) + "\n")

    def start(self) -> Sample:
        try:
            first = self.fetch()
        except Exception as e:  # noqa: BLE001 - any failure means "not confirmed"
            raise TrafficMonitorError(f"traffic monitor start-up failed: {e!r}") from None
        if first["running"] or first["waiting"]:
            raise TrafficMonitorError(
                f"engine not idle at start: running={first['running']} waiting={first['waiting']}"
            )
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._record(first)
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return first

    def _loop(self) -> None:
        while not self._stop.wait(self.interval_s):
            try:
                self._record(self.fetch())
            except Exception:  # noqa: BLE001 - counted, never fatal mid-session
                self.errors += 1

    def stop(self, own_calls: int) -> dict:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.interval_s + 5)
        time.sleep(0)  # let the server settle its counters
        self._record(self.fetch())
        start, end = self.samples[0], self.samples[-1]
        delta = int(end["success_total"] - start["success_total"])
        return {
            "samples": len(self.samples),
            "sample_errors": self.errors,
            "counter_start": int(start["success_total"]),
            "counter_end": int(end["success_total"]),
            "counter_delta": delta,
            "own_calls": own_calls,
            "unexplained_requests": delta - own_calls,
            "max_running": max(s["running"] for s in self.samples),
            "max_waiting": max(s["waiting"] for s in self.samples),
            "clean": delta == own_calls,
        }
