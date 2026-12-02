# P4 development-only injection pilot: results

Date: 2026-12-02 (UTC).

| Item | Value |
|---|---|
| Namespace | `results/raw/p4_dev_pilot/bb5390a49a69` (backend `openai_compat`, gpu-node-1) |
| Mock smoke | `results/raw/p4_dev_pilot/70ae8cfec04e` |
| Tables | `results/tables/p4/` (real) and `results/tables/p4_mock/` (mock) |
| Scripts | `scripts/p4_analysis.py` and `scripts/p4_mock_smoke_check.py` |
| Protocol | `docs/p4_fault_protocol.md` (v1, frozen before any branch ran) |

**Scope:**
- Sources: the 18 `prompt_dev` tasks (6 per dataset), E0 B3 runs at repetition 0. 0 held-out and 0 main-candidate tasks.
- One branch per (source × location × operator × severity), plus identity and placebo controls.
- Model, prompts (v1), sampling (D-031), `server_json_schema`, workflow and limits are inherited unchanged from E0 (`99487b39ef44`).

**This pilot validates operators.** n ≤ 11 per cell. The intervals are wide, and no effect size here is confirmatory.

## 1. Execution and resources

| | Value |
|---|---|
| Planned branches | 216 = 18 sources × 2 locations × (identity + P0 + F1 S1/S2 + F2 S1/S2) |
| Executable | 145 = 72 controls + 73 injected |
| Not applicable | 71 (see §2) |
| Model calls | 216: L1 = executor + verifier, L2 = verifier. The dry run predicted 216 |
| Tokens (server_reported) | 210,706 input / 16,367 output. The dry run predicted 211,941 / 16,259 |
| Wall clock | 58 s (00:01:47–00:02:45 UTC). Max branch latency 6.8 s |
| Background traffic | vLLM `request_success_total` Δ = **216**, which equals our calls. 0 running and 0 waiting at preflight |
| Terminations | 144 completed, 1 rejected (the first REJECT observed in this project) |
| Context | Worst prompt ≈ 2,131 tokens, against a budget of 4,096 − 768 (`max_tokens`) = 3,328. Nothing truncated |

## 2. Injection quality

Counts are branches. "Invalid" counts candidate mutations rejected by the semantic validator before execution; they are never executed.

| Cell | Planned | Excluded (protocol) | N/A structural | N/A no valid target | **Applicable** | Invalid candidates |
|---|---:|---:|---:|---:|---:|---:|
| F1 L1 S1 | 18 | 6 | 0 | 2 | **10** | 12 |
| F1 L1 S2 | 18 | 6 | 0 | 6 | **6** | 26 |
| F1 L2 S1 | 18 | 6 | 2 | 3 | **7** | 8 |
| F1 L2 S2 | 18 | 6 | 0 | 2 | **10** | 2 |
| F2 L1 S1 | 18 | 0 | 5 | 2 | **11** | 12 |
| F2 L1 S2 | 18 | 0 | 5 | 5 | **8** | 56 |
| F2 L2 S1 | 18 | 6 | 1 | 1 | **10** | 9 |
| F2 L2 S2 | 18 | 6 | 1 | 0 | **11** | 0 |
| P0 L1 / L2 | 18 / 18 | 0 | 0 | 0 | **18 / 18** | 0 |

**Applicability:**
- F1: 33/72 overall (46%), or 33/48 (69%) of the non-excluded cells.
- F2: 40/72 overall (56%).

**HumanEval:** F2 L1 applied to 1 of 6 code sources; only one dev plan restated a docstring example (both severities, sandbox-validated). Other code cells are excluded by protocol.

**Validity of the 73 executed injected branches:**
- **Structural validity:** 73/73 (100%).
- **Semantic validity, from the validator:** 73/73 (100%) by construction; every branch carries its validator evidence. The evidence types are reference recompute (math), gold titles or answer (QA), the sandbox (code) and the unchanged evaluator for corrupted answers.
- **Semantic audit coverage:** a manual review covered 73/73, and every one introduced the intended missing or false information.
- **Two cosmetic artifacts:**
  - The F1-L2 sentence split breaks on the abbreviation "St.", leaving a fragment.
  - Several QA entity swaps are **type-incongruent** (a person → "MLS Cup 2003"), which may make them easier to detect than natural errors.

**Mutation examples (math):**
- F2 L1: `$80 → $60`; the reference recomputes 440 → 330.
- F2 L2 S2: answer `440 → 330`.

## 3. Controls

| Control | Pairs | Success agreement | Identical final answer |
|---|---:|---:|---:|
| E0 historical identity replay, dev subset, L1, all reps | 54 | 54/54 | 52/54 |
| E0 historical identity replay, dev, rep 0 | 18 | 18/18 | 17/18 |
| P4 identity vs E0 source, L1 | 18 | 18/18 | 17/18 |
| P4 identity vs E0 source, L2 | 18 | 18/18 | 18/18 |
| **Placebo vs identity, L1** | 18 | **17/18** | **13/18** |
| Placebo vs identity, L2 | 18 | 18/18 | 17/18 |

- On dev, seed-matched identity branches reproduce E0 exactly on success (36/36).
- **The whitespace placebo is not inert at L1:** it changed the final answer text in 5/18 runs and success in 1/18 (in the direction of more correct).
- Surface-format sensitivity is therefore comparable in size to some fault effects below. Any fault effect must be read against the placebo, not against zero.

## 4. Behavioural outcomes (paired with the identity branch of the same source and location)

"Recovery" is the final correctness on clean-qualified sources, where the E0 candidate was correct. "Propagation" uses the §6 signatures.

| Cell | n | Final success | Paired: identity better / injected better / equal | Mean degradation | Recovery (clean-qualified) | Propagation: yes / no / unmeasurable | Unrelated failures |
|---|---:|---:|---|---:|---:|---|---:|
| identity L1 | 18 | 10/18 | — | — | 9/9 | — | — |
| identity L2 | 18 | 10/18 | — | — | 9/9 | — | — |
| P0 L1 | 18 | 11/18 | 0 / 1 / 17 | −.056 | 9/9 | — | — |
| P0 L2 | 18 | 10/18 | 0 / 0 / 18 | .000 | 9/9 | — | — |
| F1 L1 S1 | 10 | 7/10 | 0 / 0 / 10 | .000 | 7/7 | 0 / 10 / 0 | 0 |
| F1 L1 S2 | 6 | 4/6 | 1 / 0 / 5 | .167 | 4/4 | 1 / 5 / 0 | 0 |
| F1 L2 S1 | 7 | 4/7 | 1 / 0 / 6 | .143 | 4/4 | 1 / 1 / 5 | 0 |
| F1 L2 S2 | 10 | 9/10 | 0 / 1 / 9 | −.100 | 7/7 | 0 / 4 / 6 | 0 |
| F2 L1 S1 | 11 | 5/11 | 3 / 1 / 7 | .182 | 4/6 | 7 / 3 / 1 | 1 |
| F2 L1 S2 | 8 | 5/8 | 2 / 1 / 5 | .125 | 3/5 | 5 / 2 / 1 | 1 |
| F2 L2 S1 | 10 | 4/10 | 4 / 0 / 6 | .400 | 4/7 | 4 / 6 / 0 | 0 |
| F2 L2 S2 | 11 | 4/11 | 3 / 0 / 8 | .273 | 3/6 | 3 / 8 / 0 | 3 |

**Pooled paired counts (identity better / injected better / equal):**
- F2: **12 / 2 / 26** (n = 40).
- F1: 2 / 1 / 30 (n = 33).
- P0: 0 / 1 / 35 (n = 36).

**Observations (diagnostic, development data only):**
1. **F2 produces observable faults; F1 mostly does not.**
   - The F2 signature appears in 19/40 branches: the corrupted value or entity is in the downstream output, or a math answer is consistent with the corruption.
   - F1 propagated in 2/33, and in 11/33 it was unmeasurable. Deleting a plan fact is largely neutralised because the executor still sees the full task and re-derives the information. This is the re-derivation threat noted in P2.8.
2. **L2 corruption of intermediate values (F2 S1) degraded outcomes most** (4/10 identity better, none the other way). The verifier, given a corrupted derivation with an unchanged answer, sometimes "revised" towards the corrupted derivation.
3. **Corrupted answers at L2 (F2 S2) were caught often but repaired rarely.**
   - The verifier revised or rejected 9/11 of them (clean identity baseline: 8/18).
   - Only 3/6 clean-qualified sources ended correct.
   - 3 failures carry no propagation signature: the verifier replaced the corrupted answer with a *different* wrong one. These are counted as "unrelated downstream failure" under §6, which **overstates unrelatedness**; see §7.

## 5. Verifier outcomes

c = correctness of the candidate the verifier saw. At L2 that is the delivered (possibly corrupted) candidate. Decision split: ACCEPT / REVISE with a changed answer / REVISE with the same answer / REJECT.

| Branches | n | C→C | I→C | C→I | I→I | Accept / Rev-changed / Rev-same / Reject | Incorrect among accepts | Accepts among incorrect candidates |
|---|---:|---:|---:|---:|---:|---|---|---|
| identity L1 | 18 | 9 | 1 | 0 | 8 | 10 / 3 / 5 / 0 | 4/10 | 4/9 |
| identity L2 | 18 | 9 | 1 | 0 | 8 | 10 / 4 / 4 / 0 | 4/10 | 4/9 |
| placebo L1 | 18 | 10 | 1 | 0 | 7 | 9 / 3 / 6 / 0 | 4/9 | 4/8 |
| placebo L2 | 18 | 9 | 1 | 0 | 8 | 11 / 3 / 4 / 0 | 4/11 | 4/9 |
| F1 L1 | 16 | 11 | 0 | 0 | 5 | 8 / 4 / 3 / 1 | 0/8 | 0/5 |
| F1 L2 | 17 | 11 | 2 | 0 | 4 | 7 / 4 / 6 / 0 | 1/7 | 1/6 |
| F2 L1 | 19 | 6 | 4 | 2 | 7 | 8 / 10 / 1 / 0 | 3/8 | 3/11 |
| F2 L2 | 21 | 4 | 4 | 3 | 10 | 4 / 15 / 2 / 0 | 2/4 | 2/14 |

**False rejection:**
- Correct candidates among REJECTs: 0/1 (one reject, F1 L1, of an incorrect candidate).
- REJECTs among correct candidates: 0 in every cell.
- Undefined in every cell without a reject.

**Two denominators are kept on purpose:**
- "Incorrect among accepts" is precision-like.
- "Accepts among incorrect candidates" is a miss rate.
- They diverge sharply under F2 L2 (2/4 vs 2/14). A single "false acceptance" number would hide that.

**Verifier-induced degradation (C→I):** 0 on clean dev branches (0/18 at each location), compared with 17/100 on E0 held-out (D-036). Development n is too small to compare the two.

## 6. Uncertainty and sample limitations

- One source run per task, 18 tasks, and ≤ 11 branches per cell. A 3/11 difference has a Wilson 95% interval of roughly [.10, .57]. All per-cell statements are descriptive.
- Branches from the same source share upstream content and seeds, so cells are not independent.
- The dev tasks were used for G03 prompt development. They are not a random sample of the main distribution.
- HumanEval contributes 2 injected branches. Code-domain fault behaviour is essentially unmeasured.

## 7. Measurement limitations and recommended protocol revisions (for P5; not applied here)

1. **F1 under full task context:** observable propagation was unmeasurable or absent in 31/33 branches. Recommendation: pre-register the **restricted-context variant** (plan §8.3: the executor receives the plan, not the full task) as the F1 condition, or report F1 strictly as a *robustness* condition.
2. **Propagation signatures are text-based.** For F1 they depend on the identity branch mentioning the unit (unmeasurable in 11/33). For F2 L2 S2, "not propagated but wrong" conflates a failed repair with an unrelated error. Recommendation: add a **repair-outcome** category ("changed but still wrong") and score F1 by whether the downstream derivation uses a substitute value.
3. **Placebo sensitivity at L1** (5/18 answer-text changes): retain the placebo in every fault comparison, and consider two placebo replicates to estimate surface-format noise.
4. **Type-incongruent entity swaps** in QA: consider a type-constrained distractor rule (same entity type), which needs an independent type source. It is not implemented.
5. **Sentence splitter** for F1 L2 S1: add an abbreviation guard. This is cosmetic, but it changes the surface form.
6. **HumanEval:** a mutation-testing validator for F2 L2 is needed before code enters fault experiments.
