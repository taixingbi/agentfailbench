# Gate G5 report: protocol v2, context comparison, dev pilot v2, main-study candidate

Date: 2026-12-02 (UTC). **Decision: G5 PASS.**

The criteria are those of the P5 authorization §10. **No minimum F1 degradation was required, and the protocol was not changed after any v2 branch ran.** The one refinement (entity typing) was made offline before execution and is logged in v2 §8.

## 1. Acceptance criteria

| # | Criterion | Evidence | Status |
|---|---|---|---|
| G5.1 | Protocol v2 explicitly versioned | `docs/p5_fault_protocol_v2.md` (`p5-fault-protocol-v2`), separate engine `experiments/injection_v2.py`, branch IDs `inj2_…`, config `protocol_version` dispatch (D-041) | **PASS** |
| G5.2 | Historical P4 results unchanged | P4 config hashes (`bb5390a49a69`, `70ae8cfec04e`) and manifests re-plan byte-identically (`test_historical_p4_namespaces_are_unchanged`). v1 operator output unchanged under the version switch. E0 audit ok | **PASS** |
| G5.3 | Operator corrections validated | Splitter: 6 abbreviation and boundary tests, plus the v1 artifact reproduced and fixed under v2. Typed QA swaps: tests plus pilot (117 operator refusals, 0 type mismatches). Year rule test | **PASS** |
| G5.4 | Context comparisons include matched clean controls | C00 and C10 identity branches for all 36 sources. 2×2 on 44 matched pairs (43/44 identical mutations). Clean restriction cost reported | **PASS** |
| G5.5 | Placebo effects measured | Three variants. Four measures (exact, normalized, answer-key, correctness) per variant and pooled: correctness change .099 [.036, .175] | **PASS** |
| G5.6 | Propagation categories have explicit evidence requirements | Protocol v2 §4 (ordered rules with required evidence); `evaluators/propagation.py`; 13 unit tests; coverage .947 | **PASS** |
| G5.7 | Regression and Docker tests pass | `make test` **301 passed, 0 skipped**; `pytest -m docker` 14/14; lint clean | **PASS** |
| G5.8 | Mock audit passes | `p5_dev_pilot_v2/917127dbebd9`: 605/605, audit ok, E1–E7 pass (1,211 checks), traffic Δ = own calls | **PASS** |
| G5.9 | Dev-only real-model pilot completes | `p5_dev_pilot_v2/72c4cc3a84ba`: 605/605 branches, 958 calls, audit ok, resume no-op | **PASS** |
| G5.10 | No held-out or main-candidate tasks exposed | Sources are 12 `prompt_dev` tasks only. The main manifest validation confirms no overlap. No main-task namespace exists | **PASS** |
| G5.11 | Traffic monitoring works | Positive start-up enforced (a test refuses to run without it). Resume session: 16 samples, Δ 956 = own calls. The interrupted session's gap is documented and reconciled (§3) | **PASS** |
| G5.12 | Main-study sizing and uncertainty documented | `docs/p5_main_study_sizing.md`: 4 scenarios, R = 1/3/5, placebo-adjusted, design effect, Holm; resources; explicit non-coverage | **PASS** |
| G5.13 | Candidate main-study manifest passes offline validation | `scripts/p5_validate_main_manifest.py`: 16/16 checks (scope, isolation, draft refusal, hash pinning, grid, budget) | **PASS** |
| G5.14 | Remaining measurement limitations reported | `p5_pilot_results.md` §7, `p5_context_analysis.md` caveats, sizing §4, this report §4 | **PASS** |

## 2. B03 interruption and recovery (R01–R04)

| Step | ETA | Actual | Result |
|---|---|---|---|
| R01 status check | 1–2 min | 16 s | No process alive (stale lock, PID 11422 dead). 2/605 branches done. Traffic log had the start-up sample only |
| R02 audit partial namespace | 1–2 min | 18 s | Lock removed after confirming the PID was dead. Audit ok on 2 traces. 603 missing (956 calls). No partial traces |
| R03 resume missing only | 0–7 min | 3 m 44 s | Same hash and IDs. 603 executed. Traffic clean (Δ 956 = 956) |
| R04 final audit and reconciliation | 1–3 min | 5 s | Audit ok 605/605. No-op resume. Counter 212,018 → 212,983 = 958 recorded + 7 unrecorded in-flight |

## 3. Monitoring gap

- **What is missing:** session 1 (01:12:21 UTC) has only its start-up sample (212,018, idle). It was interrupted before the next 15 s sample.
- **Unrecorded requests:** the 9 server-side completions it caused include 7 with no recorded result. They are attributed to in-flight branches cancelled at interruption, with up to 8 in flight.
- **Status of that attribution:** an inference consistent with all observations; no independent sample confirms it.
- **Engine state:** idle before session 1 and before session 2.

## 4. Remaining limitations

- **F1:** behaviourally weak under the realistic full context. Its main-study role is reduced to secondary or diagnostic (D-043).
- **Placebo noise:** ≈ 10% correctness change limits resolvable effects to about ≥ .10 with 200 tasks.
- **Text-based propagation evidence:** may miss paraphrased propagation. "Transformed" is detectable for math only.
- **Restricted context:** changes outputs by itself and is a different system, not a better measurement.
- **Typing rule:** conservative; 29/60 dev titles were unknown, which reduces QA F2 applicability (44/72).
- **HumanEval:** no fault coverage. The mutation validator is deferred.
- **Pilot base:** sizing rests on 12 dev tasks with imprecise ICCs; the main-candidate difficulty may differ.

## 5. Decision

All G5 criteria pass. Local commit and annotated tag `p5-g5-pass`. **Not pushed.** P6 has not been started, no research freeze has been made, and no main experiment has been run.
