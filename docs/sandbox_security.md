# Sandbox Security — HumanEval code execution (P2)

**Status: VALIDATED** on Docker Desktop 29.3.0 (Apple M4, arm64), image `python:3.11-slim@sha256:61e01f72680f86a5279ad510818ab7b2ee9f049822589d4e34e33e044360356c`.

## Threat model
- Model-generated code may be buggy, resource-hungry, or accidentally harmful (file deletion, network calls, fork loops).
- We do **not** assume code written specifically to escape Docker, or to forge the benchmark's result channel. Those are out of scope and listed under Limitations.
- Generated code is never executed on the host.

## Controls (`evaluators/sandbox.py::docker_args`)

| Requirement | Control |
|---|---|
| Network disabled | `--network none` |
| Non-root | `--user 65534:65534` (nobody) |
| Read-only root FS | `--read-only` |
| Temporary writable FS | `--tmpfs /tmp:rw,nosuid,nodev,noexec,size=16m` |
| No privileged mode | not set; `--security-opt no-new-privileges` |
| Restricted capabilities | `--cap-drop ALL` (CapEff = 0, verified) |
| No Docker socket | no mounts of any kind: the program arrives on **stdin** |
| No host filesystem | no `-v` / `--mount`; host paths absent (verified) |
| No host credentials / env | no `-e` / `--env`; host env vars not inherited (verified) |
| CPU / memory | `--cpus 1`, `--memory 256m --memory-swap 256m`, in-process `RLIMIT_AS` 1 GiB |
| Process count | `--pids-limit 64` |
| Files | `--ulimit nofile=64`, `--ulimit fsize=8MiB` |
| IPC | `--ipc none` |
| Timeout | host-side 15 s wall clock, then `docker kill`; `--rm` removes the container |
| Reproducible image | pinned by digest; `--pull never`, so a missing image is an infrastructure error |

## Validation evidence (`tests/integration/test_sandbox.py`; all ran, none skipped)

| Case | Expected | Observed |
|---|---|---|
| Correct solution | passed | ✅ (also 164/164 HumanEval canonical solutions) |
| Incorrect solution | failed | ✅ (also 0/164 `pass` stubs pass) |
| Syntax error | syntax_error | ✅ |
| Runtime exception | runtime_error | ✅ |
| `sys.exit(0)` before tests | not passed | ✅ runtime_error |
| Infinite loop | timeout, killed | ✅ (~3 s at a 3 s limit; no leftover containers) |
| 2 GiB allocation | memory_limit | ✅ MemoryError via RLIMIT_AS |
| 700 MiB touched allocation (> cgroup) | memory_limit | ✅ |
| Write to `/etc`, `/usr` | denied | ✅ read-only FS |
| Write > 16 MiB to `/tmp` | denied | ✅ |
| Execute a file from `/tmp` | denied | ✅ noexec |
| Docker socket / host home / `~/.ssh` visible | absent | ✅ |
| TCP connect to 1.1.1.1:53 / DNS lookup | fail | ✅ |
| 300 forks | capped below 300 | ✅ pids limit |
| Host env var probe | not inherited | ✅ |
| Printed fake result line | ignored | ✅ (per-run nonce) |
| Missing image | `SandboxUnavailable` (not scored) | ✅ |

## Limitations
- **Result channel.** The outcome is reported on stdout behind a random per-run nonce. That stops accidental forgery, but code that inspects the wrapper's memory can read the nonce. This is acceptable for benchmark solutions; it would not be acceptable for adversarial code.
- **Kernel boundary.** Docker shares a kernel (here, Docker Desktop's Linux VM) and is not a VM-grade boundary. gVisor/Firecracker would be stronger but were not set up (no host changes without authorization).
- **No seccomp customization.** Docker's default seccomp profile applies.
- **Exit 137 attribution.** Exit 137 without our timeout is attributed to the OOM killer. Other SIGKILL sources are not distinguished.
- **Platform.** Validated on arm64 Docker Desktop. The P3 GPU host may run x86_64 Linux. Confirm that the pinned digest resolves on that platform (it was recorded on arm64; whether it is the multi-arch index digest was not verified), then re-run `pytest -m docker` and `multiagentfailbench evaluators validate-humaneval` on any new host before scoring.
