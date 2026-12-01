# Gate G3 report: P3 minimal workflow and E0 clean-baseline qualification

Date: 2026-12-01 (UTC). **Decision: G3 PASS** (infrastructure qualification).

The criteria are the ones fixed before E0 in `docs/p3_design.md` §3 and §1, and the D-028 output-format rule. **No new criterion, and no accuracy threshold, was introduced after the results were seen.**
- Results: `docs/p3_e0_results.md`.
- Timings: `docs/block_tracking.jsonl`.
- Tables: `results/tables/e0/`.

## 1. Acceptance criteria (`docs/p3_design.md` §3)

| # | Criterion (pre-registered) | Evidence | Status |
|---|---|---|---|
| A1 | 100% of planned runs end in a recorded terminal state, with no missing or duplicate run IDs | 720/720 completed and 180/180 replays completed. 900 unique run IDs. `audit`: missing 0, complete | **PASS** |
| A2 | Audit passes, including hash chains and run checksums | `audit_report.json`: ok, 0 errors, trace schema 0.2.0 ×720, replay set ok | **PASS** |
| A3 | No reference leakage. The canary test is extended to real tasks: pilot reference strings never appear in recorded contexts | `scripts/e0_leakage_audit.py` over 1,980 recorded contexts: system prompt = frozen template 1,980/1,980; TASK section = task input 1,980/1,980; other sections are upstream model messages only. 59 long reference strings, **0 hits**. `tests/research/test_isolation.py` passes | **PASS** |
| A4 | Every agent message is recorded | 1,980 `agent_invocation` = 1,980 `model_response`. 2,160 `message_created` = 1,620 main (one per call) + 540 replay (180 reused, unchanged planner messages + 360 new executor/verifier messages); `audit` chain check ok | **PASS** |
| A5 | Termination rules are enforced | max 3 calls per run (limit 3); max run latency 23.8 s (limit 600 s); terminal states recorded on every run | **PASS** |
| A6 | Re-running the same manifest skips completed runs | `run`, `replay` and `resume` re-run: 0 executed, server request counter unchanged (211,802) | **PASS** |
| A7 | Resource usage measured (tokens per run, latency per run, wall clock for 720 runs) | 1,240,215 / 189,168 tokens (server_reported); per-run and per-agent p50/p95; baseline wall clock 11 m 02 s, replays 2 m 03 s | **PASS** |

## 2. Work items (`docs/p3_design.md` §1)

| # | Item | Status |
|---|---|---|
| 3.1 | Research prompts | `v1` qualified: 1 of 3 revisions, every revision logged, tuned on the 18 dev tasks only (D-032, D-035) |
| 3.2 | Output-format policy (rule set in advance: switch if invalid > 5%) | strict 5.6% > 5% → `server_json_schema`, applied uniformly and recorded in the hash. E0 invalid rate **0.0%** (1,980 calls) |
| 3.3 | Verifier policy | `no_answer` on reject, recorded. Not exercised in E0: 0 rejects |
| 3.4 | Baselines B0–B3 | B1 k = 3 = B3's measured median calls. Token mismatch reported (B3 +19% input, −15% output) |
| 3.5 | Run-level config | `e0_pilot.yaml`, hash `99487b39ef44`; sampling fixed in advance (D-031) |
| 3.6 | Evaluation wiring | sandbox concurrency 4; 0 infrastructure errors; 100% coverage |
| 3.7 | Outputs | parquet, metrics.json (all, heldout, dev), checksums written |
| 3.8 | Smoke before scale | G05: 24/24 runs and manual trace review |
| 3.9 | Replay CLI | 180 identity replays, lineage 180/180 |
| §2 (b) | Clean-qualified subset (B3 ≥ 2/3, rule frozen before E0) | 43/60 pilot tasks (32/42 held-out) |

## 3. Measurement validity

- **Background traffic:**
  - The user confirmed the reservation before execution.
  - The server request counter equals our call count exactly: Δ 1,620 for the baseline and Δ 360 for the replays.
  - There were 0 unmatched requests, and 0 requests between 03:10 and 13:17 UTC.
  - No measurement is unqualified.
- **Server state:** not modified. There were no restarts, cache resets or config changes, and gpu-node-2 was not used.

## 4. Deviations and corrections

1. **Docker sandbox tests skipped since G07.** G06 (≈03:13 UTC) recorded 228 passed, including the 14 Docker tests. From G07-B01 (12:23 UTC) onward, the suite reports **214 passed, 14 skipped**. The skipped tests are the `pytest -m docker` sandbox tests.
   - **Cause of the skip:** their `docker_available()` probe runs `docker image inspect <name>@<digest>`. Since some point between 03:13 and 12:23 UTC, Docker 29.3 (containerd image store) answers "No such image" for the pinned image, even though `docker images` still lists it with the pinned digest.
   - `docker run --pull never` with the same reference works.
   - The Docker daemon was not restarted in between (running since 03:04:39 UTC). The cause is undetermined; no image was pulled or removed by us.
   - Scoring does not use this probe. The sandbox was validated directly in G07-B03: `validate-humaneval` passed 164/164 canonical solutions and 0/164 negative stubs. E0 had 0 sandbox failures.
   - The probe fix is deferred (D-037). G3 does not depend on these tests.
2. **Project rename** (user request during G07-B02): MultiAgentFailBench (D-034). All seven existing namespace hashes are unchanged.
3. **Reservation wait.** G07-B03 checks finished at 12:33 UTC. Execution started at 13:17 UTC, after the user confirmed the reservation. The 44 min wait is not counted as block time.

## 5. Scientific outcome (does not affect the gate)

Held-out TSR: B0 .833, B1 .849, B2 .794, B3 .690.
- Verification lowers TSR (B3 − B2 −.103 [−.175, −.032]). This comes from `revise`: of correct candidates, 17 turned incorrect and 4 incorrect candidates were corrected.
- Under the authorization, scientific underperformance is not an infrastructure failure. It is documented as a diagnostic result for P4 planning (D-036), not as main-study evidence.

## 6. Gate decision

All pre-registered G3 criteria pass. Local commit and annotated tag `p3-g3-pass`. **Not pushed.**

## 7. Proposed P4 blocks (preliminary; need a separate authorization)

| Block | Task | Preliminary ETA |
|---|---|---:|
| P4-B01 | Fix the Docker probe (D-037); re-run `pytest -m docker` | 5–10 min |
| P4-B02 | Fault-operator design doc: plan / candidate corruption taxonomy mapped to MAST categories, applicability matrix, severity levels, pre-registered metrics (CRR on the clean-qualified subset, against the replay noise floor and the clean `revise` degradation rate) | 30–60 min |
| P4-B03 | Implement injection operators as `resume_from` transforms (new messages and hashes; metadata hidden from agents); unit and isolation tests | 45–90 min |
| P4-B04 | Mock-backend injection smoke, audit and lineage checks | 10–20 min |
| P4-B05 | Real-model injection pilot on the prompt-dev tasks only (sizing, operator sanity) | 15–30 min |
| P4-B06 | Gate G4 report | 10–20 min |

These ETAs are preliminary engineering estimates. P4-B05 needs a GPU reservation.
