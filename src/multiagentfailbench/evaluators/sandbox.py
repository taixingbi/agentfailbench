"""Isolated execution of untrusted Python in a locked-down Docker container.

Security controls (see docs/sandbox_security.md):
  --network none, non-root uid 65534, --read-only rootfs, small noexec tmpfs at /tmp,
  --cap-drop ALL, no-new-privileges, pids / memory / swap / CPU / nofile / fsize limits,
  --ipc none, no volume mounts at all (the program arrives on stdin), no -e environment,
  image pinned by digest, host-side wall-clock timeout followed by `docker kill`.

Result integrity: the in-container wrapper reports the outcome on stdout behind a per-run
random nonce, and the host ignores everything else. This prevents *accidental* forgery by
printed output. It does NOT defend against code written to inspect the wrapper and forge a
result; that is acceptable for model-generated benchmark solutions and documented as a limit.
"""

from __future__ import annotations

import json
import secrets
import shutil
import subprocess
import time
import uuid
from typing import Literal

from pydantic import Field

from multiagentfailbench.schemas.common import FrozenModel

PINNED_IMAGE = (
    "python:3.11-slim@sha256:61e01f72680f86a5279ad510818ab7b2ee9f049822589d4e34e33e044360356c"
)

SandboxStatus = Literal[
    "passed",
    "failed",
    "syntax_error",
    "runtime_error",
    "timeout",
    "memory_limit",
    "no_result",
    "sandbox_error",
]

# Runs inside the container. Keep it dependency-free and short.
_WRAPPER = r"""
import json, resource, sys
p = json.loads(sys.stdin.read())
nonce = p.pop("nonce"); src = p.pop("program"); mem = p.pop("as_limit_bytes")
try:
    resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
except Exception:
    pass
_out = sys.__stdout__
def _report(status, detail=""):
    _out.write("\n" + nonce + json.dumps({"status": status, "detail": str(detail)[:2000]}) + "\n")
    _out.flush()
try:
    code = compile(src, "<candidate>", "exec")
except (SyntaxError, ValueError) as e:
    _report("syntax_error", repr(e)); raise SystemExit(0)
except MemoryError:
    _report("memory_limit", "MemoryError during compile"); raise SystemExit(0)
del p, src
g = {"__name__": "__main__", "__builtins__": __builtins__}
try:
    exec(code, g)
except AssertionError as e:
    _report("failed", "AssertionError: " + str(e))
except MemoryError:
    _report("memory_limit", "MemoryError")
except SystemExit as e:
    _report("runtime_error", "SystemExit(%r)" % (e.code,))
except BaseException as e:
    _report("runtime_error", type(e).__name__ + ": " + str(e))
else:
    _report("passed")
"""


class SandboxConfig(FrozenModel):
    image: str = PINNED_IMAGE
    docker_bin: str = "docker"
    timeout_s: float = Field(default=15.0, gt=0)
    memory_mb: int = Field(default=256, ge=32)
    address_space_mb: int = Field(default=1024, ge=64)
    cpus: float = Field(default=1.0, gt=0)
    pids_limit: int = Field(default=64, ge=8)
    tmpfs_mb: int = Field(default=16, ge=1)
    nofile: int = Field(default=64, ge=16)
    fsize_bytes: int = Field(default=8 * 1024 * 1024, ge=1024)


class SandboxResult(FrozenModel):
    status: SandboxStatus
    detail: str = ""
    exit_code: int | None = None
    duration_ms: float = 0.0
    stdout_tail: str = ""
    stderr_tail: str = ""


class SandboxUnavailable(RuntimeError):
    """Infrastructure failure: never to be scored as a task failure."""


def docker_args(cfg: SandboxConfig, name: str) -> list[str]:
    return [
        cfg.docker_bin, "run", "--rm", "-i",
        "--name", name,
        "--network", "none",
        "--user", "65534:65534",
        "--read-only",
        "--tmpfs", f"/tmp:rw,nosuid,nodev,noexec,size={cfg.tmpfs_mb}m",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--pids-limit", str(cfg.pids_limit),
        "--memory", f"{cfg.memory_mb}m",
        "--memory-swap", f"{cfg.memory_mb}m",
        "--cpus", str(cfg.cpus),
        "--ulimit", f"nofile={cfg.nofile}:{cfg.nofile}",
        "--ulimit", f"fsize={cfg.fsize_bytes}:{cfg.fsize_bytes}",
        "--ipc", "none",
        "--hostname", "sandbox",
        "--workdir", "/tmp",
        "--pull", "never",
        cfg.image,
        "python", "-I", "-B", "-c", _WRAPPER,
    ]  # fmt: skip


def _image_present(cfg: SandboxConfig) -> bool:
    try:
        r = subprocess.run(
            [cfg.docker_bin, "image", "inspect", cfg.image],
            capture_output=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


def docker_available(cfg: SandboxConfig | None = None) -> bool:
    """True iff the pinned image is present locally AND the hardened sandbox actually runs it.

    D-037: with Docker Desktop's Resource Saver, the VM is stopped after idling and
    `docker image inspect` is answered "No such image" without waking the engine, while
    `docker run` wakes it. A failed inspect is therefore followed by one real sandbox canary
    (same hardened flags, `--pull never`, pinned digest), and the inspect must then succeed.
    Nothing is ever pulled, so the requirement is never weakened.
    """
    cfg = cfg or SandboxConfig()
    if shutil.which(cfg.docker_bin) is None:
        return False
    if _image_present(cfg):
        return True
    try:
        canary = run_program("pass", cfg)
    except SandboxUnavailable:
        return False
    return canary.status == "passed" and _image_present(cfg)


def run_program(program: str, cfg: SandboxConfig | None = None) -> SandboxResult:
    cfg = cfg or SandboxConfig()
    nonce = "AFBRESULT_" + secrets.token_hex(16) + ":"
    name = "afb-sbx-" + uuid.uuid4().hex[:16]
    payload = json.dumps(
        {"nonce": nonce, "program": program, "as_limit_bytes": cfg.address_space_mb * 2**20}
    )
    t0 = time.monotonic()
    try:
        proc = subprocess.run(
            docker_args(cfg, name),
            input=payload,
            capture_output=True,
            text=True,
            timeout=cfg.timeout_s,
            check=False,
        )
    except subprocess.TimeoutExpired as e:
        subprocess.run([cfg.docker_bin, "kill", name], capture_output=True, timeout=30, check=False)
        return SandboxResult(
            status="timeout",
            detail=f"wall-clock limit {cfg.timeout_s}s",
            duration_ms=(time.monotonic() - t0) * 1000,
            stdout_tail=_tail(e.stdout),
        )
    except OSError as e:
        raise SandboxUnavailable(f"cannot start docker: {e}") from e
    dur = (time.monotonic() - t0) * 1000
    if proc.returncode == 125 or "Unable to find image" in proc.stderr:
        raise SandboxUnavailable(f"docker run failed: {proc.stderr.strip()[:500]}")

    result_line = next(
        (ln for ln in reversed(proc.stdout.splitlines()) if ln.startswith(nonce)), None
    )
    common = dict(
        exit_code=proc.returncode,
        duration_ms=dur,
        stdout_tail=_tail(proc.stdout.replace(nonce, "<nonce>")),
        stderr_tail=_tail(proc.stderr),
    )
    if result_line is None:
        if proc.returncode == 137:  # SIGKILL from the cgroup OOM killer (we did not time out)
            return SandboxResult(status="memory_limit", detail="killed (exit 137)", **common)
        return SandboxResult(status="no_result", detail="no result line", **common)
    data = json.loads(result_line[len(nonce) :])
    return SandboxResult(status=data["status"], detail=data.get("detail", ""), **common)


def _tail(s: str | bytes | None, n: int = 2000) -> str:
    if s is None:
        return ""
    if isinstance(s, bytes):
        s = s.decode("utf-8", "replace")
    return s[-n:]
