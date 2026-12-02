"""D-037: the Docker probe must survive Docker Desktop Resource Saver without being weakened."""

import subprocess

from multiagentfailbench.evaluators import sandbox
from multiagentfailbench.evaluators.sandbox import SandboxResult, SandboxUnavailable


class _Docker:
    """Fake docker CLI: `image inspect` fails while the VM 'sleeps'; a run wakes it."""

    def __init__(self, asleep: bool, run_status: str | Exception = "passed") -> None:
        self.asleep = asleep
        self.run_status = run_status
        self.inspects = 0
        self.runs = 0

    def subprocess_run(self, args, **kw):
        assert args[1:3] == ["image", "inspect"], args
        self.inspects += 1
        return subprocess.CompletedProcess(args, 1 if self.asleep else 0, b"", b"")

    def run_program(self, program, cfg=None):
        self.runs += 1
        if isinstance(self.run_status, Exception):
            raise self.run_status
        self.asleep = False
        return SandboxResult(status=self.run_status)


def _patch(monkeypatch, fake: _Docker) -> None:
    monkeypatch.setattr(sandbox.shutil, "which", lambda _b: "/usr/bin/docker")
    monkeypatch.setattr(sandbox.subprocess, "run", fake.subprocess_run)
    monkeypatch.setattr(sandbox, "run_program", fake.run_program)


def test_awake_engine_needs_no_canary(monkeypatch):
    fake = _Docker(asleep=False)
    _patch(monkeypatch, fake)
    assert sandbox.docker_available() is True
    assert (fake.inspects, fake.runs) == (1, 0)


def test_sleeping_engine_is_woken_by_a_real_canary_then_reinspected(monkeypatch):
    fake = _Docker(asleep=True)
    _patch(monkeypatch, fake)
    assert sandbox.docker_available() is True
    assert (fake.inspects, fake.runs) == (2, 1)


def test_canary_failure_means_unavailable(monkeypatch):
    fake = _Docker(asleep=True, run_status="runtime_error")
    _patch(monkeypatch, fake)
    assert sandbox.docker_available() is False


def test_missing_image_means_unavailable(monkeypatch):
    fake = _Docker(asleep=True, run_status=SandboxUnavailable("Unable to find image"))
    _patch(monkeypatch, fake)
    assert sandbox.docker_available() is False


def test_canary_uses_hardened_args_and_never_pulls():
    args = sandbox.docker_args(sandbox.SandboxConfig(), "x")
    assert args[args.index("--pull") + 1] == "never"
    assert sandbox.PINNED_IMAGE in args and "@sha256:" in sandbox.PINNED_IMAGE
    assert args[args.index("--network") + 1] == "none"
