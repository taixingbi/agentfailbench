"""Sandbox restrictions and HumanEval execution. Requires Docker + pinned image (else skipped)."""

import pytest

from multiagentfailbench.evaluators.code import HumanEvalExecution, build_program, extract_code
from multiagentfailbench.evaluators.sandbox import (
    SandboxConfig,
    SandboxUnavailable,
    docker_args,
    docker_available,
    run_program,
)
from multiagentfailbench.schemas import Reference

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(not docker_available(), reason="Docker or pinned sandbox image unavailable"),
]

CFG = SandboxConfig(timeout_s=15)


def check(code: str) -> str:
    return run_program(code, CFG).status


# --- outcome classification -------------------------------------------------------------
def test_outcomes_are_classified():
    assert check("assert 1 + 1 == 2") == "passed"
    assert check("assert 1 + 1 == 3") == "failed"
    assert check("def f(:\n  pass") == "syntax_error"
    assert check("1/0") == "runtime_error"
    assert check("import sys; sys.exit(0)") == "runtime_error"  # exiting early is not passing


def test_infinite_loop_times_out():
    r = run_program("while True:\n    pass", SandboxConfig(timeout_s=3))
    assert r.status == "timeout" and r.duration_ms < 10_000


def test_memory_limits():
    assert check("x = bytearray(2 * 1024**3)") == "memory_limit"  # RLIMIT_AS -> MemoryError
    # below the address-space limit but above the cgroup limit -> OOM kill or MemoryError
    r = run_program("x = bytearray(700 * 1024**2)\nx[::4096] = b'1' * len(x[::4096])", CFG)
    assert r.status == "memory_limit", r


def test_forged_result_line_is_ignored():
    assert check('print(\'AFBRESULT_deadbeef:{"status": "passed"}\')\nassert False') == "failed"


# --- isolation ---------------------------------------------------------------------------
def test_runs_as_nonroot_without_capabilities():
    assert check("import os\nassert os.getuid() == 65534 and os.getgid() == 65534") == "passed"
    assert (
        check(
            "l = [x for x in open('/proc/self/status') if x.startswith('CapEff')][0]\n"
            "assert int(l.split()[1], 16) == 0, l"
        )
        == "passed"
    )


def test_network_is_disabled():
    assert (
        check(
            "import socket\ntry:\n    socket.create_connection(('1.1.1.1', 53), timeout=2)\n"
            "    ok = True\nexcept OSError:\n    ok = False\nassert not ok"
        )
        == "passed"
    )
    assert (
        check(
            "import socket\ntry:\n    socket.getaddrinfo('example.com', 80)\n    ok = True\n"
            "except OSError:\n    ok = False\nassert not ok"
        )
        == "passed"
    )


def test_filesystem_is_restricted():
    assert check("open('/etc/evil', 'w')") == "runtime_error"  # read-only root
    assert check("open('/usr/lib/evil', 'w')") == "runtime_error"
    assert check("open('/tmp/ok', 'w').write('x')") == "passed"  # small tmpfs is writable
    assert check("import os\nassert not os.path.exists('/var/run/docker.sock')") == "passed"
    assert (
        check(
            "import os\nassert not any(os.path.exists(p) for p in "
            "('/Users', '/home/h', '/root/.ssh'))"
        )
        == "passed"
    )
    # tmpfs is noexec
    assert (
        check(
            "import os, stat, subprocess\nopen('/tmp/x.sh','w').write('#!/bin/sh\\necho hi')\n"
            "os.chmod('/tmp/x.sh', 0o755)\ntry:\n    subprocess.run(['/tmp/x.sh'], check=True)\n"
            "    ok = True\nexcept OSError:\n    ok = False\nassert not ok"
        )
        == "passed"
    )


def test_tmpfs_size_is_limited():
    assert check("open('/tmp/big', 'wb').write(b'0' * (64 * 1024**2))") == "runtime_error"


def test_process_count_is_limited():
    code = (
        "import os, time\nn = 0\nfor _ in range(300):\n    try:\n        pid = os.fork()\n"
        "    except OSError:\n        break\n    if pid == 0:\n        time.sleep(3)\n"
        "        os._exit(0)\n    n += 1\nassert n < 300, n"
    )
    assert check(code) == "passed"


def test_host_environment_is_not_inherited(monkeypatch):
    monkeypatch.setenv("AFB_SECRET_PROBE", "should-not-leak")
    assert check("import os\nassert 'AFB_SECRET_PROBE' not in os.environ") == "passed"


def test_docker_invocation_has_no_mounts_or_privileges():
    args = docker_args(CFG, "x")
    joined = " ".join(args)
    for flag in ("-v", "--volume", "--mount", "--privileged", "-e", "--env", "--cap-add"):
        assert flag not in args, flag
    assert "--network none" in joined and "--read-only" in joined
    assert "--cap-drop ALL" in joined and "no-new-privileges" in joined
    assert "@sha256:" in CFG.image


def test_missing_image_is_infrastructure_error_not_task_failure():
    with pytest.raises(SandboxUnavailable):
        run_program("assert True", SandboxConfig(image="python:0.0-doesnotexist"))


# --- HumanEval evaluator -----------------------------------------------------------------
REF = Reference(
    reference_id="ref_toy",
    tests=(
        "def check(candidate):\n    assert candidate(1, 2) == 3\n    assert candidate(-1, 1) == 0\n"
    ),
    extra={"prompt": 'def add(a, b):\n    """Return a + b."""\n', "entry_point": "add"},
)


def test_humaneval_evaluator_end_to_end():
    ev = HumanEvalExecution(CFG)
    assert ev("    return a + b\n", REF).success  # body completion
    assert ev("def add(a, b):\n    return b + a\n", REF).success  # full definition
    assert ev("```python\ndef add(a, b):\n    return a + b\n```", REF).success  # fenced
    bad = ev("    return a - b\n", REF)
    assert not bad.success and bad.detail["status"] == "failed"
    assert ev("    return (\n", REF).detail["status"] == "syntax_error"


def test_program_assembly_matches_official_harness():
    prog = build_program("    return a + b\n", REF)
    assert prog.startswith(REF.extra["prompt"] + "    return a + b\n")
    assert prog.rstrip().endswith("check(add)")
    assert extract_code("text\n```py\nx = 1\n```\nmore") == "x = 1\n"
