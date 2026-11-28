# P3 Design — Minimal multi-agent workflow and E0 clean-baseline qualification

Status: **IN PROGRESS (offline preparation complete; endpoint-dependent items pending).** Items 3.3, 3.4, 3.6, 3.7 and 3.9 are implemented and tested offline on the mock backend (P3-B02..B05; D-020..D-025). For 3.1, 3.2 and 3.5, offline candidates are ready but neither qualified nor selected: the unqualified `v1-draft.1` prompts (D-026), the output-policy candidates and decision rule (D-028), and `e0_pilot.draft.yaml` with the prompt-dev split (D-027, D-029, D-030). 3.8 and the real-model halves of 3.1, 3.2 and 3.5 need the endpoint. See `docs/gpu_qualification_runbook.md`. No real model has been run.

## 0. Preconditions (blocking)
1. **GPU host access.** A reachable vLLM endpoint for Qwen/Qwen2.5-7B-Instruct, exported as `AFB_QWEN_BASE_URL`, and the host's hardware recorded via `doctor --probe`. Not available from this Mac.
2. **Serving record.** vLLM version, launch arguments, model and tokenizer revisions (HF commit SHAs), dtype, `max_model_len`, prefix-caching and batch-invariance settings. These are pinned into `configs/models/qwen2.5-7b-vllm.yaml` **before** any E0 run.
3. **Sandbox on the scoring host.** If HumanEval is scored on a different host from this Mac, re-run `pytest -m docker` and `evaluators validate-humaneval` there first (`docs/sandbox_security.md`).

## 1. Work items

| # | Item | Notes |
|---|---|---|
| 3.1 | Research prompts v1 (planner / executor / verifier / single) | Replace the v0 skeletons. Domain-neutral role instructions plus a per-domain *answer-format* line (number / code / short span). Versioned and hashed. **Tuned on pilot tasks only, at most a fixed number of revisions, every revision logged.** Main tasks are never used. |
| 3.2 | Output-format policy (revisit D-009) | Measure the invalid-output rate on the pilot under strict parsing. If above a threshold set in advance (e.g., 5%), switch to vLLM guided JSON decoding (`response_format` / `guided_json`), applied **uniformly** to all conditions and recorded in the config hash. |
| 3.3 | Verifier policy | P1 maps `reject` to `rejected` with no answer. Make this configurable: (a) reject → no answer; (b) reject → fall back to the candidate. Choose one for E0 and record it; the other belongs to E5 (recovery). |
| 3.4 | Baselines B0–B3 | B0 single agent, 1 call. B2 planner+executor. B3 planner+executor+verifier. **B1 matched-budget single agent:** self-consistency with k samples and majority vote on the evaluator-normalized answer, k chosen to match B3's **measured** median calls (primary) and reported against generated tokens (secondary). Needs a small `single_sc` workflow; no new framework. |
| 3.5 | Run-level config | `configs/experiments/e0_pilot.yaml`: 60 pilot tasks × {B0, B1, B2, B3} × 3 reps = 720 runs; temperature/top-p fixed in advance; per-run seeds per D-010. |
| 3.6 | Evaluation wiring | The runner already calls `evaluate` in a worker thread. Add a HumanEval sandbox concurrency cap (e.g., 4), and route `SandboxUnavailable` to an `evaluation_infra_error` status that is recorded and re-runnable, never scored. |
| 3.7 | Outputs (plan §19) | `evaluation_results.parquet` (from run_status), `metrics.json` (TSR per domain × baseline with task-clustered bootstrap CIs; invalid-output, natural-failure, verifier false-accept/false-reject, calls, tokens by usage source, latency p50/p95), `checksums.sha256` (already written by audit). |
| 3.8 | Smoke before scale | 6 tasks (2 per domain) × 4 baselines × 1 rep against the real endpoint; manual trace review; then the full E0 pilot. |
| 3.9 | Counterfactual replay CLI | Expose `ChainWorkflow.resume_from` as `experiment replay` (identity transform only). This is needed for the E0 clean-vs-clean noise-floor estimate that P5 depends on. |

## 2. Metrics from E0 (definitions frozen before the run)
- **TSR** per domain × baseline. Infrastructure errors are excluded from the denominator and reported separately.
- **Invalid-output rate, completion rate, terminal-state distribution.**
- **Verifier acceptance; false acceptance** (accept ∧ evaluator-incorrect) **and false rejection** (reject ∧ the candidate would have been evaluator-correct, computed by scoring the rejected candidate offline).
- **Usage:** server-reported tokens, calls, and latency per role.
- **Variability:** per-task success across 3 reps; share of tasks that are always / never / sometimes correct (floor/ceiling).
- **Qualification outputs:**
  - (a) the complete task population;
  - (b) a clean-qualified subset (tasks with B3 success ≥ 2/3), defined *before* E0 and used only for conditional recovery analysis (CRR).

## 3. Acceptance (G3 + E0 infrastructure targets)
- 100% of planned runs end in a recorded terminal state, with no missing or duplicate run IDs. Audit passes, including hash chains and run checksums.
- No reference leakage: the canary test is extended to real tasks (the reference strings of pilot tasks never appear in recorded contexts).
- Every agent message is recorded. Termination rules are enforced. Re-running the same manifest skips completed runs.
- Resource usage is measured (tokens/run, latency/run, wall-clock for 720 runs). This informs P5/P6 sizing.

## 4. Resource estimate (assumptions, to be replaced by measurements)
- E0 pilot: 720 runs, about 1.8k calls (B1 adds roughly k calls per run).
- At an assumed ~1.2k input / ~350 output tokens per call (HotpotQA ~+1.5k input), that is ~2–3M input and ~0.7M output tokens. This is **not measured**; the smoke run will replace it.
- One RTX 3090 with vLLM batching should handle this within hours, but that is **unverified** until the endpoint exists.
- CPU side: up to 720 × 1/3 HumanEval sandbox runs at ~0.2 s each, which is negligible.

## 5. Risks
- **Ceiling effects** (GSM8K / HumanEval contamination) could leave little room for fault effects. E0 will quantify this.
- **Re-derivation** (`failure_applicability_matrix.md`): the executor can bypass plan faults. The pre-registered lever is the restricted-context variant.
- **Prompt overfitting to the pilot:** limit revisions and log every one.
- **vLLM nondeterminism** even with seeds (D-003): measured by identity replay in E0/P5.

## 6. Out of scope for P3
Fault operators (P4), Star/Graph topologies (E4), recovery policies (E5), budgets (E6), the second model.
