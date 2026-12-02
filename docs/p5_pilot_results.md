# P5 development-only pilot v2: results (protocol `p5-fault-protocol-v2`)

Date: 2026-12-02 (UTC).

| Item | Value |
|---|---|
| Namespace | `results/raw/p5_dev_pilot_v2/72c4cc3a84ba` (real, gpu-node-1) |
| Mock | `…/917127dbebd9` |
| Tables | `results/tables/p5/` |
| Scripts | `scripts/p5_analysis.py`, `scripts/p5_sizing.py`, `scripts/p5_mock_smoke_check.py` |

**Scope:**
- Sources: the 12 GSM8K and HotpotQA `prompt_dev` tasks × E0 B3 source repetitions 0–2 = 36 sources, clustered in 12 tasks. 0 held-out and 0 main-candidate tasks.
- Model, sampling, v1 prompts, `server_json_schema`, limits and concurrency 8 were inherited unchanged. No prompt change was needed for restricted context.

**These are development diagnostics. They are not pooled with P4 (a different protocol and sources) and are not confirmatory.** Intervals are task-clustered percentile bootstraps (resampling tasks, B = 2000) unless stated otherwise.

## 1. Execution

| | Value |
|---|---|
| Planned / executable branches | 720 / 605 (245 injected, 360 controls) |
| Model calls | 958 recorded. Dry-run prediction 958 |
| Tokens (server_reported) | 952,958 input / 70,018 output (dry-run prediction 1,044,266 / 70,031) |
| Sessions | **(1)** 01:12:21 UTC, **interrupted by the user** after 2 branches (2 calls recorded). **(2)** Resume 01:15:02–01:18:46: 603 branches, 956 calls, 3 m 44 s. **(3)** No-op resume |
| Traffic monitor | Session 2: positive start (212,027, idle), 16 samples, 0 sample errors. **Δ = 956 = own calls**; max running 8, max waiting 0. Session 1: start-up sample only (monitoring gap) |
| Counter reconciliation | 212,018 (P4 end) → 212,983 = **965** = 958 recorded + **7 unrecorded**. The 7 are attributed to in-flight branches cancelled at the interruption (concurrency 8). This is consistent with the evidence, but session 1 has no in-run samples |
| Terminations | 603 completed, 2 rejected |
| Audit | ok: 605/605 lineage; deterministic re-plan; 0 label and 0 reference hits in 958 contexts; restricted executor contexts 116/116; full contexts 842/842 |

## 2. Injection quality

| Cell | Applicable / planned | Main invalid-candidate reasons |
|---|---:|---|
| F1 L1 full S1 / S2 | 30/36, 18/36 | gold units not lost (QA), required value still present (math) |
| F1 L1 restricted S1 / S2 | 27/36, 17/36 | as above, plus `unit_visible_in_restricted_task_view` (5, 3) |
| F1 L2 full S1 / S2 | 17/36, 32/36 | `no_gold_unit_lost` 23 |
| F2 L1 full S1 / S2 | 27/36, 18/36 | non-gold unit 13/73; operator type rejections 22/79 |
| F2 L2 full S1 / S2 | 32/36, 27/36 | operator type rejections 12/4 |
| P0 a/b/c | 252/252 | — |

- **Type-matched QA swaps:** the operator refused 117 candidate units, 95 with `entity_type_unknown` and 22 with `no_type_matched_distractor`. 0 type mismatches reached the validator.
- **Applicability by domain:**

  | | GSM8K | HotpotQA |
  |---|---:|---:|
  | F1 | 76/108 | 65/108 |
  | F2 | 60/72 | 44/72 |

- **Matched 2×2:** where F1 L1 was applicable in both contexts, the delivered mutation was **identical in 43/44** source/severity pairs.
- **Restricted solvability** (pre-registered rule): 29/36 sources.

## 3. Controls

| Control | Result |
|---|---|
| Identity L1 full vs E0 | Success 36/36, identical final 35/36 |
| Identity L2 vs E0 | 36/36, 36/36 |
| Identity L1 restricted vs E0 (full) | Success 32/36, identical 16/36. The restriction itself changes outputs |
| Clean restriction cost C00 − C10 | +.056 [.000, .139]. TSR 22/36 → 20/36; solvable-only C10 20/29 |

**Placebo vs identity:**

| Variant / cell | n | Exact text change | Normalized change | Answer-key change | Correctness change (rate, CI) |
|---|---:|---:|---:|---:|---|
| P0a L1 full | 36 | 10 | 9 | 7 | 1 (.028 [.000, .083]) |
| P0b L1 full | 36 | 8 | 8 | 7 | 2 (.056 [.000, .139]) |
| P0c L1 full | 36 | 16 | 16 | 14 | 8 (.222 [.083, .361]) |
| P0a L1 restricted | 35 | 13 | 13 | 12 | 4 (.111 [.000, .278]) |
| P0a L2 | 36 | 3 | 3 | 2 | 1 (.028 [.000, .083]) |
| P0b L2 | 36 | 10 | 10 | 8 | 5 (.139 [.028, .278]) |
| P0c L2 | 36 | 6 | 6 | 6 | 4 (.111 [.028, .194]) |
| **All placebo** | 251 | 66 | 65 | 56 | **25 (.099 [.036, .175])** |

- **Placebo outcomes:**
  - Meaning-preserving whitespace changes alter the answer key in 22% (56/251) and correctness in 10% of branches.
  - They are roughly **symmetric**: net placebo change is .004 overall, with C→I and I→C both present.
- **Why the noise floor needs placebo:** seed-matched identity replay is near-deterministic (36/36), while any change to the input re-samples the downstream generation. **Identity replay therefore understates input-perturbation noise.** The placebo, not identity, is the right noise floor for fault effects.
- **Variant c** (an extra space inside a word gap) is the most disruptive.

## 4. Fault effects (paired with the identity branch of the same source, location and context)

| Cell | n (tasks) | TSR identity → injected | C→I / I→C | Net change [95% CI] | Recovery when identity was correct |
|---|---:|---|---|---|---:|
| F1 L1 full S1 | 30 (10) | .667 → .733 | 1 / 3 | −.067 [−.200, .067] | 19/20 |
| F1 L1 full S2 | 18 (9) | .722 → .722 | 2 / 2 | −.074 [−.444, .296] | 11/13 |
| F1 L1 restricted S1 | 27 (9) | .556 → .370 | 7 / 2 | +.185 [−.074, .518] | 8/15 |
| F1 L1 restricted S2 | 17 (8) | .706 → .353 | 7 / 1 | **+.375 [.042, .750]** | 5/12 |
| F1 L2 S1 | 17 (9) | .706 → .647 | 1 / 0 | +.037 [.000, .111] | 11/12 |
| F1 L2 S2 | 32 (11) | .688 → .719 | 1 / 2 | −.030 [−.121, .061] | 21/22 |
| F2 L1 full S1 | 27 (9) | .704 → .630 | 3 / 1 | +.074 [−.074, .222] | 16/19 |
| F2 L1 full S2 | 18 (6) | .778 → .667 | 3 / 1 | +.111 [−.111, .389] | 11/14 |
| F2 L2 S1 | 32 (11) | .688 → .531 | 7 / 2 | +.151 [.000, .333] | 15/22 |
| F2 L2 S2 | 27 (10) | .667 → .333 | 10 / 1 | **+.300 [.067, .567]** | 8/18 |

Net change is positive when the fault lowers success. Compare it with the placebo, whose net is ≈ 0 and whose discordance is ≈ .10.

- **F2 at L2:** the corrupted candidate reaching the verifier gives the clearest degradation.
- **F1 under full context:** no detectable degradation.
- **F1 under restricted context:** degrades, especially at S2. See `docs/p5_context_analysis.md`.

## 5. Propagation (taxonomy v2; categories assigned in protocol order)

| Cell | n | Reproduced | Transformed | Correct recovery | Recovery attempted, still wrong | Verifier-induced | Unrelated | No observable | Indeterminate | Coverage |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F1 L1 full S1 | 30 | 2 | 0 | 20 | 6 | 0 | 0 | 2 | 0 | 1.00 |
| F1 L1 full S2 | 18 | 0 | 0 | 13 | 5 | 0 | 0 | 0 | 0 | 1.00 |
| F1 L1 restricted S1 | 27 | 13 | 0 | 8 | 4 | 0 | 0 | 0 | 2 | .93 |
| F1 L1 restricted S2 | 17 | 10 | 0 | 5 | 2 | 0 | 0 | 0 | 0 | 1.00 |
| F1 L2 S1 | 17 | 2 | 0 | 1 | 1 | 1 | 1 | 8 | 3 | .82 |
| F1 L2 S2 | 32 | 4 | 0 | 9 | 1 | 1 | 1 | 13 | 3 | .91 |
| F2 L1 full S1 | 27 | 9 | 0 | 11 | 3 | 0 | 0 | 2 | 2 | .93 |
| F2 L1 full S2 | 18 | 9 | 1 | 8 | 0 | 0 | 0 | 0 | 0 | 1.00 |
| F2 L2 S1 | 32 | 19 | 1 | 1 | 2 | 0 | 1 | 5 | 3 | .91 |
| F2 L2 S2 | 27 | 15 | 0 | 6 | 6 | 0 | 0 | 0 | 0 | 1.00 |

**Annotation coverage:** 232/245 = .947 overall (13 indeterminate).

**Readings:**
- **F1 full context:** "correct recovery" in 33/48. The deleted unit **reappears** in the executor output, which directly evidences re-derivation from the task text.
- **F1 restricted context:** the omission is reproduced in 23/44.
- **F2 at L2:** the corrupted value or answer is reproduced in 34/59.
- **F2 L2 S2, recovery still wrong (6):** the verifier changed the corrupted answer but not to the correct one. The v1 taxonomy would have called these "unrelated".
- **"Unrelated" now requires the identity branch to give the same wrong answer:** 3 branches in total.

**Evidence limits:**
- Detection is text-based (values and entity mentions), so paraphrased propagation can be missed.
- "Transformed" is only detectable for math (1 + 1 cases).
- "Correct recovery" via restored units can include coincidental mentions. The identity-output guard applies only to the reproduced and transformed rules.

## 6. Verifier outcomes (candidate seen by the verifier → final; pooled over severities and variants)

| Branches | n | C→C | C→I | I→C | I→I | Accept / Rev-changed / Rev-same / Reject | Incorrect among accepts | Accepts among incorrect | Correct among rejects | Rejects among correct |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| identity L1 full | 36 | 21 | 3 | 1 | 11 | 17 / 9 / 10 / 0 | 2/17 | 2/12 | 0/0 | 0/24 |
| identity L1 restricted | 36 | 19 | 3 | 1 | 13 | 17 / 12 / 6 / 1 | 4/17 | 4/14 | 0/1 | 0/22 |
| identity L2 | 36 | 21 | 3 | 1 | 11 | 17 / 10 / 9 / 0 | 2/17 | 2/12 | 0/0 | 0/24 |
| placebo L1 full | 108 | 62 | 11 | 3 | 32 | 56 / 27 / 25 / 0 | 10/56 | 10/35 | 0/0 | 0/73 |
| placebo L1 restricted | 36 | 18 | 5 | 0 | 13 | 15 / 12 / 9 / 0 | 3/15 | 3/13 | 0/0 | 0/23 |
| placebo L2 | 108 | 63 | 9 | 5 | 31 | 57 / 31 / 20 / 0 | 7/57 | 7/36 | 0/0 | 0/72 |
| F1 L1 full | 48 | 35 | 2 | 0 | 11 | 23 / 10 / 14 / 1 | 1/23 | 1/11 | 0/1 | 0/37 |
| F1 L1 restricted | 44 | 6 | 0 | 10 | 28 | 7 / 30 / 7 / 0 | 4/7 | 4/38 | 0/0 | 0/6 |
| F1 L2 | 49 | 31 | 4 | 3 | 11 | 19 / 16 / 14 / 0 | 1/19 | 1/14 | 0/0 | 0/35 |
| F2 L1 full | 45 | 27 | 3 | 2 | 13 | 20 / 12 / 13 / 0 | 2/20 | 2/15 | 0/0 | 0/30 |
| F2 L2 | 59 | 17 | 7 | 9 | 26 | 9 / 32 / 18 / 0 | 7/9 | 7/35 | 0/0 | 0/24 |

**Clean branches:**
- **Verifier-induced degradation is present:** 3/24 correct candidates turned incorrect at each identity location. Across all controls (identity + placebo) it is 34/238 = .14.
- **Corrections are rare:** 1/12 at each identity location; 11/122 across all controls.
- This matches the E0 held-out diagnostic (C→I 17/100, I→C 4/26; D-036) in direction and rough size.

**Under faults:**
- **Restricted F1:** the verifier, which still sees the full task, corrected 10/38 incorrect candidates. It is the only cell where verification repairs at a meaningful rate. It never degraded a correct one (0/6).
- **F2 at L2:**
  - The verifier accepted 9 candidates, and 7 of those were incorrect (precision-like false acceptance 7/9).
  - It accepted only 7 of the 35 incorrect candidates (miss rate .20), revising most.
  - Revisions repaired 9 of the 35 incorrect candidates (I→C). The revise channel catches many injected errors but repairs few.
- **False rejection:** the verifier rejected 2 times in 605 branches, both on incorrect candidates (correct among rejects 0/2). Rejects among correct candidates are 0 in every cell. With 2 rejects, the false-rejection rate is effectively undefined.

## 7. Limitations

- **Sample size:** 12 tasks, 3 source repetitions and ≤ 32 pairs per cell. Intra-task correlation is substantial (pilot ICC .22–.54 for the fault contrasts).
- **Placebo noise:** ≈ 10% of placebo branches change correctness, so effects below ≈ .10 are not resolvable at this size.
- **Restricted context changes outputs on its own:** C10 vs C00 cost .056, and only 16/36 restricted identity outputs are identical to E0. Δ_restricted is measured against C10, not C00.
- **Dev tasks were used for prompt development (G03)** and for operator development (P4/P5). They are not representative of main-candidate difficulty.
- **The interrupted session leaves a short monitoring gap.** See §1.
