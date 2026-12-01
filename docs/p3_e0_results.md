# P3 E0 results: clean-baseline qualification (G07–G08)

Date: 2026-12-01 (UTC). Authorization: "G07–G08 Authorization — E0 Clean Baseline Experiment" (user, 2026-12-01).
gpu-node-1 only, reserved by the user for the measurement window. gpu-node-2 was not used, and no server configuration was changed.
**This is a qualification experiment, not main-study evidence.** n = 42 held-out tasks (14 per dataset), one model, one topology.

Every number below is regenerated from the namespace by the committed scripts:
- Frozen metrics (D-022): `experiment metrics` produces `results/tables/e0/metrics*.json`.
- Supplementary definitions: `scripts/e0_analysis.py` produces `e0_analysis.json`. Its definitions are in its docstring and were written before E0 outcomes were read.
- Leakage: `scripts/e0_leakage_audit.py` produces `e0_leakage_audit.json`.
- Audit: `audit_report.json` and `e0_audit_extended.json`.

## 1. What was run

| Item | Value |
|---|---|
| Config | `configs/experiments/e0_pilot.yaml`, hash `sha256:99487b39ef44…`, namespace `results/raw/e0_pilot/99487b39ef44` (git-ignored) |
| Model | Qwen/Qwen2.5-7B-Instruct @ `a09a3545…` (model and tokenizer), vLLM 0.17.1, float16, max_model_len 4096, gpu_mem 0.80, prefix caching on (`configs/models/qwen2.5-7b-vllm-node1-e0.yaml`) |
| Prompts | `v1` (qualified, byte-identical to v1-draft.2; D-035), `server_json_schema` output policy (D-032) |
| Sampling | T 0.7, top_p 0.8, top_k 20, repetition_penalty 1.05, max_tokens 768, seed 20261128 (per-call seeds derived from the run seed, role and position) |
| Baselines | B0 single · B1 self-consistency over 3 samples · B2 planner→executor · B3 planner→executor→verifier. Self-refinement was not run. |
| Tasks | 60 pilot tasks (20 GSM8K / 20 HotpotQA / 20 HumanEval) × 4 baselines × 3 reps = **720 runs**. Primary results are on the 42 held-out tasks; the 18 prompt-dev tasks are reported separately (D-030). 0 main-candidate tasks (checked against all 300 IDs). |
| Replays | Identity replay of all 180 B3 runs from the planner→executor edge. The upstream plan is reused unchanged, and the executor and verifier are re-run with the **same run seed**. |
| Concurrency | 8, fixed for both phases, in the runner's manifest order |

## 2. Execution and integrity

| Check | Result |
|---|---|
| Terminal states | 720/720 `completed`; replays 180/180 `completed`. No timeouts, budget stops, rejections or invalid outputs |
| Run IDs | 900 unique. Every result carries config hash `99487b39ef44` |
| Audit (`audit`) | ok: hash chains, checksums, trace schema 0.2.0 ×720, replay set ok, 0 tmp leftovers |
| Model calls | baseline **1,620** (B0 1, B1 3, B2 2, B3 3 per run, with no exceptions); replays **360**. Every call ≤ 3 per run |
| Output format | 1,980 / 1,980 parsed. Invalid 0.0%, schema violations 0, truncation 0. `finish_reason` = stop on all 1,980 |
| Token accounting | 1,980 / 1,980 `server_reported`. 0 estimated, 0 unavailable |
| Evaluation coverage | 100% (main and replays). 0 evaluator or sandbox infrastructure failures. HumanEval scored in the pinned Docker sandbox |
| Reference isolation | 1,980 / 1,980 recorded contexts: system prompt = frozen template, TASK section = task input byte for byte, other sections are upstream model messages only. 59 long reference strings (≥ 20 chars) searched: **0 hits** |
| Resume | Re-running `run`, `replay` and `resume` on the complete namespace executed 0 runs and made 0 server requests |
| Budget | max 3 calls per run (limit 3). Max run latency 23.8 s (limit 600 s) |
| Background traffic | Server `request_success_total`: 209,822 before, 211,442 after the baseline (Δ 1,620 = ours), 211,802 after the replays (Δ 360 = ours). Unchanged between 03:10 and 13:17 UTC. Running requests ≤ 8 and waiting 0 throughout (15 s samples, `e0_server_counters.txt`). **0 unmatched requests.** |

No measurement is marked unqualified.

## 3. Task success rate (TSR)

The 95% CIs are task-clustered percentile bootstraps (B = 2000). Successes are counted over scored runs.

### 3.1 Held-out (primary; 42 tasks, 126 runs per baseline)

| Baseline | Overall | GSM8K | HotpotQA | HumanEval |
|---|---|---|---|---|
| B0 single | **.833** (105/126) [.738, .921] | .976 [.929, 1] | .786 [.571, .952] | .738 [.571, .881] |
| B1 SC-3 | **.849** (107/126) [.754, .937] | .952 [.857, 1] | .857 [.643, 1] | .738 [.571, .857] |
| B2 plan→exec | **.794** (100/126) [.675, .905] | .810 [.595, 1] | .786 [.571, .952] | .786 [.571, .952] |
| B3 plan→exec→verify | **.690** (87/126) [.579, .802] | .690 [.500, .857] | .619 [.429, .810] | .762 [.595, .905] |

### 3.2 Prompt-dev tasks (18 tasks, reported separately; used for G03 tuning)

| Baseline | Overall | GSM8K | HotpotQA | HumanEval |
|---|---|---|---|---|
| B0 | .685 [.481, .889] | .833 | .722 | .500 |
| B1 | .667 [.481, .852] | .778 | .722 | .500 |
| B2 | .611 [.389, .815] | .667 | .667 | .500 |
| B3 | .574 [.370, .778] | .611 | .611 | .500 |

The dev tasks are harder than the held-out tasks under every baseline. The ordering B0 ≈ B1 > B2 > B3 is the same in both subsets.

### 3.3 Paired differences (held-out; task-level, 95% bootstrap CI)

| Comparison | Overall | GSM8K | HotpotQA | HumanEval | Tasks better / worse |
|---|---|---|---|---|---|
| B1 − B0 (repeated generation) | +.016 [−.040, .071] | −.024 | +.071 | .000 | 4 / 2 |
| B2 − B0 (planning + execution) | −.040 [−.143, .063] | −.167 [−.381, .024] | .000 | +.048 | 5 / 7 |
| B3 − B2 (verification) | **−.103 [−.175, −.032]** | −.119 [−.238, .000] | **−.167 [−.286, −.071]** | −.024 | 2 / 14 |
| B3 − B1 (3 calls each) | **−.159 [−.270, −.048]** | **−.262 [−.429, −.119]** | **−.238 [−.405, −.095]** | +.024 | 4 / 20 |

B1 and B3 both use 3 calls, but **their actual cost is not matched**:

| Baseline | Calls | Input tokens per run | Output tokens per run | Latency p50 / p95 |
|---|---|---|---|---|
| B1 | 3 | 2,104 | 366 | 8.9 s / 16.0 s |
| B3 | 3 | 2,498 | 311 | 8.1 s / 13.1 s |

B3 reads 19% more input and generates 15% fewer output tokens. B3 − B1 is therefore a comparison at equal call count, not at equal compute.

## 4. Verifier analysis (B3)

The verifier never chose `reject` (0 of 180). Every run ended in `accept` or `revise`.

| Held-out (126 runs) | Count |
|---|---|
| Executor candidate correct | 100 (.794, identical to B2's TSR) |
| Decisions | accept 65 · revise 61 · reject 0 |
| **Transitions** (candidate → final) | correct→correct **83** · incorrect→correct **4** · correct→incorrect **17** · incorrect→incorrect **22** |
| False acceptance (accept, final incorrect) | 9 / 65 = **13.8%** |
| False rejection (D-022 definition) | undefined: 0 rejects |
| REVISE, answer changed / unchanged | 35 / 26 |
| REVISE → correction (incorrect→correct) | 4 |
| REVISE → degradation (correct→incorrect) | **17** (17% of correct candidates) |
| REVISE, correct kept correct | 27 (23 unchanged, 4 reworded) |
| REVISE, incorrect stayed incorrect | 13 (10 changed to another wrong answer, 3 unchanged) |

By domain (held-out, correct→incorrect / incorrect→correct): GSM8K 6/1, HotpotQA 8/1, HumanEval 3/2. Over all 60 pilot tasks: false acceptance 20/99 = 20.2%, degradation 20 and correction 5.

**Reading (diagnostic, not a conclusion):**
- With this prompt, model and output contract, the verifier mostly re-answers instead of verifying. 48% of held-out verdicts are `revise`. When it changes the answer, it is about 4× as likely to break a correct candidate as to fix a wrong one.
- That explains the whole B3 − B2 gap: B2 and B3 run the same planner and executor and produce the same candidate accuracy (.794).
- The degradation cases are mostly substantive: a different number on GSM8K, a yes/no flip or a different entity on HotpotQA, or code broken by `import sorted` on HumanEval. A few HotpotQA cases are span expansions ("1991" → "March 23, 1991") that the exact-match criterion fails.
- In G05, one GSM8K verifier said "revise" but returned the same wrong answer. In E0 that pattern ("revise", wrong answer unchanged) occurred in 3 held-out runs. It is one instance of a broader pattern, not the main effect.

## 5. Identity replay (noise floor)

180 B3 runs were replayed from the planner→executor edge with an identical upstream plan and the same run seed. Lineage is complete: 180 / 180 parents found, all B3, all distinct, and every replay ID is unique.

| Subset | Pairs | Success agreement | S→F | F→S | Identical final answer |
|---|---|---|---|---|---|
| Held-out | 126 | .984 | 2 | 0 | .984 |
| Prompt-dev | 54 | 1.000 | 0 | 0 | .963 |
| All | 180 | **.989** | 2 (both GSM8K) | 0 | **.978** (176/180) |

The verifier decision matched in 178 / 180 replays.

**Interpretation and limits:**
- Because the seed is matched, this measures the *server-side nondeterminism floor*: batching, prefix-cache state and kernel order. It is not sampling variance.
- Matched seeds did not guarantee identical outputs: 4 / 180 final answers differed and 2 outcomes flipped.
- For P4 counterfactuals with matched seeds, a clean-vs-clean outcome disagreement of about 1.1% (2/180; 3.3% on GSM8K) is the floor that any injection effect must exceed.
- Sampling variance across seeds is captured separately by the 3 repetitions. For example, B3 held-out task variability is always 19, never 6, sometimes 17.

## 6. Resources

| | Baseline (720 runs) | Replays (180) |
|---|---|---|
| Calls | 1,620 | 360 |
| Input / output tokens (server_reported) | 1,240,215 / 189,168 | 316,477 / 31,554 |
| Wall clock at concurrency 8 | **11 m 02 s** (≈2.45 calls/s) | **2 m 03 s** |
| Run latency p50 / p95 | B0 3.1/5.3 · B1 8.9/16.0 · B2 6.5/11.0 · B3 8.1/13.1 s | 4.8 / 8.1 s |

The G06 estimate (1.23 M / 0.20 M tokens, 11–14 min) was accurate.

Per-agent call latency, p50 / p95: single 3.0 / 5.5 s · planner 3.4 / 6.7 s · executor 3.0 / 5.8 s · verifier 1.6 / 3.1 s. The verifier is fast because it has the shortest output (57 tokens mean).

## 7. Floor and ceiling effects, and domain patterns

- **GSM8K ceiling for a single agent:** B0 held-out .976 (41/42). Single-agent baselines leave almost no headroom, but the multi-agent baselines are lower: B2 .810 (the executor working from a plan) and B3 .690. The cause of the B2 drop is not established by E0.
- **HumanEval** is the only domain where the multi-agent chain is not worse (B2 .786 vs B0 .738). The verifier also changes code answers least often.
- **HotpotQA:** this is where verification hurts most (−.167). Exact-match scoring penalises span expansion.
- **Task variability (held-out B0):** always 30, never 3, sometimes 9. **Clean-qualified subset (B3 ≥ 2/3):** 32 of 42 held-out tasks, 43 of 60 pilot tasks, defined by the frozen D-022 rule.

## 8. Implications for P4 (for planning, not decided here)

- **Downstream detection:** the verifier stage almost never rejects. Under fault injection, B3 "detection" will appear only as `revise`, and E0 shows that `revise` is noisy even on clean inputs. Injection effects on B3 must be measured against the clean-revise degradation rate (17%), not against zero.
- **Noise floor:** with matched seeds it is about 1–3% outcome disagreement. This gives P4 paired designs good sensitivity.
- **Ceiling:** B0/B1 on GSM8K are near 1.0. Faults injected upstream of the executor in B2/B3 have headroom; single-agent conditions do not.
- **Cost:** a P4 replay costs about 1.75 k input / 0.18 k output tokens per branch, with p50 4.8 s.

## 9. Remaining scientific risks

- Small n: 42 held-out tasks, 14 per dataset. Domain CIs are wide (±0.2).
- One model (7B) and one verifier prompt. The verifier result may reflect prompt or contract design. B3's contract lets the verifier emit an answer, so `revise` is cheaper than `reject`. This is a design property to revisit before P6, **not** a change to E0.
- Exact-match QA scoring interacts with verifier rewording.
- The baseline prompts were tuned only for format validity. Prompt-sensitivity of the B2/B3 gap is untested.
- Dedicated access was user-confirmed for this window only. Later phases need the same guard.
