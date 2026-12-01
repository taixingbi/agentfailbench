# P3 GPU qualification report (G00–G06)

Status: **G00–G06 PASS. G07 NOT STARTED. Gate G3 PENDING.**
Date: 2026-12-01 (UTC). Authorization: "MultiAgentFailBench — GPU Qualification and G01–G06 Authorization" (user, 2026-12-01).
Host: gpu-node-1 only, reached over the dedicated wired network. gpu-node-2 was not touched. The endpoint URL lives only in `AFB_QWEN_BASE_URL` and appears in no file. No `.env` was created, because the CLI reads the variable from the shell.

Nothing on the GPU host was changed: no restart, no config change, no prefix-cache reset, no sudo, no download, no install. Host-side actions were read-only SSH commands and HTTP GETs (`/v1/models`, `/version`, `/metrics`, `/server_info`, `/openapi.json`), plus `/tokenize` for the context measurements. Main-candidate tasks were never used, and held-out pilot tasks were used only for prompt token counts (no generation, no outcomes).

Smoke and dev-subset accuracies below are **not paper evidence**: 6 tasks per domain, 1 repetition.

## 1. Block timing

| Block | Prelim. ETA | Start–end (UTC) | Elapsed | Status | Evidence |
|---|---:|---|---:|---|---|
| G00 connectivity | 2–5 min | 02:58:24–02:58:26 | 2 s | PASS | ping 0% loss, ~0.7 ms RTT; SSH key auth (`BatchMode`) → `gpu-node-1`; `/v1/models` lists `Qwen/Qwen2.5-7B-Instruct` |
| G01 serving metadata | 5–15 min | 02:58:34–03:00:28 | 1 min 54 s | PASS | §2; 60 s idle observation |
| G02 minimal inference | 5–15 min | 03:00:53–03:03:01 | 2 min 08 s | PASS | probes P1–P7 (§3); context feasibility (§4); D-031 code change |
| G03 prompt development | 20–60 min | 03:03:01–03:07:54 | 4 min 53 s | PASS | v1-draft.1 → v1-draft.2 (1 of 3 revisions; §5) |
| G04 output format | 10–25 min | 03:07:54–03:09:47 | 1 min 53 s | PASS | `server_json_schema` selected by the D-028 rule (§5) |
| G05 24-run smoke | 10–40 min | 03:09:47–03:10:58 | 1 min 11 s | PASS | 24/24 runs, audit ok, manual trace review (§6) |
| G06 audit + estimate | 5–15 min | 03:10:58–03:14:14 | 3 min 16 s | PASS | this report; full test suite + lint |

Total ≈ 15 min of block time (02:58:24–03:14:14), against the 57–175 min preliminary estimate. Remaining ETA within the authorization: 0.

## 2. Serving metadata (G01)

"Documented" is the `vllm-serving-wired` README. "Verified" is what the live server reports.

| # | Item | Documented | Verified at runtime | Source |
|---|---|---|---|---|
| 2 | Served model ID | Qwen/Qwen2.5-7B-Instruct | **Qwen/Qwen2.5-7B-Instruct** | `/v1/models` |
| 3 | Model revision | — | **a09a35458c702b33eeacc393d103063234e8bc28** | the HF cache holds exactly one snapshot, and `refs/main` points to it. The serve command passes no `--revision` (`revision=None` in the engine config), so the cached `main` snapshot is the one loaded. `refs/main` mtime equals the server start time |
| 4 | Tokenizer revision | — | same snapshot (`tokenizer_revision=None`) | engine config |
| 5 | GPU / VRAM | RTX 3090 24 GB | NVIDIA GeForce RTX 3090, 24,576 MiB; 20,207 MiB in use by the vLLM engine | `nvidia-smi` |
| 6 | Driver / CUDA | — | driver 595.71.05 (CUDA 13.2 driver API); torch 2.10.0+cu128 | `nvidia-smi`, python |
| 7 | vLLM version | — | **0.17.1** (V1 engine); transformers 4.57.6 | `/version`, python |
| 8 | dtype / quantization | float16 | **float16**, quantization none, kv_cache_dtype auto | serve args, engine config |
| 9 | max_model_len | 4096 | **4096** | `/v1/models`, serve args |
| — | GPU memory utilization | 0.85 | **0.80** (differs from the docs) | serve args |
| — | KV cache | — | 74,592 tokens (3.98 GiB); max concurrency at 4,096 tokens/request = 18.2× | server log |
| 10 | max_num_seqs | — | **not set** on the command line and not printed by the server. vLLM default applies; the exact value is unknown | serve args, `/server_info` |
| 11 | Prefix caching | — | **enabled** (`--enable-prefix-caching`) | serve args, `/server_info` |
| 12 | Chunked prefill | — | **enabled**, `max_num_batched_tokens=2048` | server log |
| 13 | Structured output | — | supported. `StructuredOutputsConfig(backend='auto')`; P4 passed | `/server_info`, probe P4 |
| 14 | Seed support | — | per-request seed honoured (P3) | probe |
| 15 | Token accounting | — | `usage` returned on 100% of calls (`server_reported`) | probe P5; 534/534 real calls |
| 16 | Cancellation | — | an aborted request stops within ≤0.5 s (P6) | probe |
| 17 | Background traffic | — | none observed (§7) | `/metrics`, log |
| 18 | generation_config.json | — | `temperature 0.7, top_p 0.8, top_k 20, repetition_penalty 1.05, do_sample true` | HF snapshot |
| 19 | Serve command | (README §3) | `vllm serve Qwen/Qwen2.5-7B-Instruct --host 0.0.0.0 --port 8000 --dtype float16 --max-model-len 4096 --gpu-memory-utilization 0.80 --enable-prefix-caching --enable-prompt-tokens-details` (env `CUDA_VISIBLE_DEVICES=0`, `VLLM_SERVER_DEV_MODE=1`); running since 2026-11-21 | `pgrep -af` |
| — | Authentication | none | **none**. HTTP 200 without a key; no `--api-key` | probe |

Other observations:
- **The server applies the model's sampling defaults.** At startup it logged "Default vLLM sampling parameters have been overridden by the model's generation_config.json: repetition_penalty 1.05, temperature 0.7, top_k 20, top_p 0.8". So a request that omits `top_k` or `repetition_penalty` silently gets 20 / 1.05. Our client sent neither field before D-031.
- **`VLLM_SERVER_DEV_MODE=1`** exposes control endpoints (`/reset_prefix_cache`, `/sleep`, `/pause`, `/update_weights`, …). None was called. The read-only `/server_info` was used for metadata.
- **Server history:** about 209k completion requests since 2026-11-21. The last inference before this session was 2026-11-24 13:26 server local time. All logged client addresses belong to this Mac.
- GPU memory left beside the engine: ~4.3 GiB. Xorg is the only other GPU process (4 MiB).

## 3. Probes and pinned settings (G02)

| Probe | Result |
|---|---|
| P1 `doctor --probe` | `served_models` = [`Qwen/Qwen2.5-7B-Instruct`] |
| P2 identity | id and `max_model_len` 4096 match |
| P3 seed | same seed → identical text; other seed → different; no seed → different |
| P3b defaults | omitting `top_k` / `repetition_penalty` gives byte-identical output to sending 20 / 1.05, consistent with the logged override |
| P4 structured output | HTTP 200; verifier `json_schema` response is valid JSON with exactly the contract keys |
| P5 usage | `prompt_tokens`, `completion_tokens`, `prompt_tokens_details.cached_tokens` present |
| P6 cancellation | 1 s client timeout: `num_requests_running` 1 → 0 within 0.5 s; 50 tokens generated, then stopped |
| P7 truncation | `max_tokens 8` → `finish_reason=length`, 8 tokens |
| Context overflow | prompt + `max_tokens` > 4096 → **HTTP 400** (mapped to `context_length`). There is no silent truncation |

**Pinned generation parameters (D-031):** `temperature 0.7, top_p 0.8, top_k 20, repetition_penalty 1.05, max_tokens 768`. Per-run seeds are derived from `seed 20261128` (unchanged). The temperature and top_p values in the drafts are now **verified** against the model's `generation_config.json`. All four values are sent explicitly on every request, so a server relaunch with `--generation-config vllm` cannot change behaviour silently. Concurrency 1 was used for the probes and concurrency 8 for the experiments.

Single-stream latency (probes): a 17-token reply took 0.36–0.42 s.

## 4. Context-length feasibility

Chat-templated prompt tokens were measured with the server tokenizer (`/tokenize`) for **all 60 pilot tasks** (no generation). The upstream message is bounded by `max_tokens` plus ~32 wrapper tokens.

| Domain | single (median / max) | planner | executor (base) | verifier (base) | Worst case downstream, `max_tokens` 1024 | Worst case at 768 |
|---|---|---|---|---|---:|---:|
| math | 194 / 249 | 250 / 305 | 214 / 269 | 286 / 341 | 2,421 | 1,909 |
| code | 273 / 489 | 305 / 521 | 293 / 509 | 365 / 581 | 2,661 | 2,149 |
| qa | 1,549 / 2,332 | 1,598 / 2,381 | 1,569 / 2,352 | 1,641 / 2,424 | **4,504 > 4,096** | **3,992 ≤ 4,096** |

At the drafts' `max_tokens` 1024, four HotpotQA pilot tasks could exceed the context **if** an upstream message used its full budget: `hotpotqa_validation_5a90843c5542995651fb517e` (dev), `…5abbcfaf5542993f40c73ba9`, `…5ac3adc35542995ef918c1e2` and `…5adc3d7455429944faac248a` (held-out). **Resolution (D-031): `max_tokens` 768.** Every pilot task then fits in the worst case. Nothing is truncated, and no task is dropped or edited. The largest output measured in 534 real calls was 318 tokens (all 534 ended with `finish_reason=stop`), so 768 does not bind. Main-candidate HotpotQA tasks (up to 12,000 characters) were not measured, and must be checked before E1+.

## 5. Prompt and output-format qualification (G03–G04)

All on the 18 prompt-dev tasks (6 per domain), B0–B3 unchanged, 1 repetition, 72 runs per namespace. No held-out or main-candidate task was run. No output was repaired.

| Namespace | Prompts | Policy | Calls | Invalid | Detail | TSR B0 / B1 / B2 / B3 (n=18 each) |
|---|---|---|---:|---:|---|---|
| `p3_prompt_dev_v1d1/ca43eb36748c` | v1-draft.1 | strict_json | 156 | **26.3%** | math 36/48 schema violations (`"answer"` emitted as a JSON number); code 5/54 no JSON object (outer braces dropped) | .28 / .22 / .22 / .17 |
| `p3_prompt_dev_v1d2/2493fda3c758` | v1-draft.2 | strict_json | 162 | **5.6%** | all 9 in `single` (B0/B1): object closed after `reasoning`, keys emitted as fragments or a second object; stray `}` | .56 / .72 / .50 / .56 |
| `p3_prompt_dev_v1d2_sjs/8a3ea0f24ceb` | v1-draft.2 | server_json_schema | 162 | **0.0%** | 0 parse, 0 schema, 0 empty, 0 model errors, 0 truncation in every role and domain | .67 / .67 / .56 / .56 |

Breakdown of the strict-JSON invalid rate by role, for v1-draft.1 → v1-draft.2: planner 0 → 0, executor 33.3% → 0, verifier 0 → 0, single 40.3% → 12.5%.

- **G03:** one revision, `v1-draft.2` (CHANGELOG). (a) The math answer-format line demands a quoted JSON string. (b) Every role is told to start with `{` and end with `}`. The two remaining revisions are unused. The 5.6% residual is structural JSON generation, which a prompt cannot reliably fix.
- **G04 (D-028 rule):** strict_json is 5.6% > 5%. P4 shows `server_json_schema` is supported, and it gives 0.0% invalid output with dev TSR in the same range. **Selected: `output_policy: server_json_schema` (D-032).** Repair cost is 0 by construction.

**Qualified prompt hashes (v1-draft.2):**

| Role | Version | Hash |
|---|---|---|
| planner | planner_v1-draft.2 | `sha256:5c68047ef16c1ff962f8094bbdcda372848ce8990963a3c8731712589d7512be` |
| executor | executor_v1-draft.2 | `sha256:ad8ecda2991d75e973038b8e0834bf0a4c5c1cb0d87add4f6f9986b563df1fa1` |
| verifier | verifier_v1-draft.2 | `sha256:2fef08f1260104b0949ae3d53b47de90455f575e42ff98f9976c4fcaa1cc3b27` |
| single | single_v1-draft.2 | `sha256:80a32368be6709b994c1bb767a5e02a417c52e3385afce677feae37b65363796` |

The set's status stays `unqualified` in code until it is copied verbatim to `v1` (status `qualified`) for E0 (D-026). That copy is part of preparing G07, not of this authorization.

## 6. Real-model smoke (G05)

`configs/experiments/p3_smoke_real.yaml` → `results/raw/p3_smoke_real/8fc1c1bb0262`. 6 `real_smoke` tasks × B0–B3 × 1 rep = 24 runs. Model config `qwen2.5-7b-vllm-node1.yaml`, v1-draft.2, server_json_schema, the D-031 sampling, concurrency 8.

| Item | Result |
|---|---|
| Runs / terminal states | 24/24 `completed` |
| Model calls | 54 (B0 1, B1 3, B2 2, B3 3 per run; medians = maxima) |
| Usage | 54/54 `server_reported`; 42,663 input + 7,162 output tokens |
| Parse failures / schema / empty / truncation / model errors | 0 / 0 / 0 / 0 / 0 |
| Evaluator infrastructure errors (unscored) | 0. HumanEval scored in the Mac Docker sandbox (`python:3.11-slim@sha256:61e01f72…`) |
| Verifier decisions (B3) | accept 3, revise 3 |
| TSR B0 / B1 / B2 / B3 | 4/6, 5/6, 4/6, 4/6 (**not evidence**) |
| Wall-clock | 28 s for 24 runs |
| Audit | `ok: true`; 24/24 complete; trace schema 0.2.0; no tmp leftovers; checksums verified |

**Manual trace review (B3, one per domain):**
- **HotpotQA `…5abd2455`:** the planner extracted the right facts, the executor answered "Razor Ramon", and the verifier accepted. EM 1.
- **HumanEval `000074`:** the executor wrote a full function, the verifier accepted, and the sandbox passed.
- **GSM8K `000008`:** the executor answered 435 (wrong; it summed the outbound leg into the distance from home). The verifier said *"made an arithmetic error in the last part"* and chose `revise`, but returned the **same** answer, 435. This is a verifier quality signal (it flags the error but does not fix it) and is relevant to E5 recovery. It is not a pipeline defect. `candidate_evaluation` is null because the final answer equals the candidate.
- Every call carried `response_format` (server_json_schema), and the agent contexts contained only task text and upstream content. No reference or injection metadata was present.

## 7. Background traffic

- **Before the runs:** a 60 s observation (02:59:06–03:00:07). `num_requests_running` and `num_requests_waiting` were 0 at every 10 s sample, and the prompt, generation and success counters did not change.
- **During every measured block:** the server's `request_success_total` delta equalled our own call count exactly (dev v1d1 156/156, v1d2 162/162, v1d2_sjs 162/162, smoke 54/54). No other client was served while we measured.
- **Dedicated access is NOT confirmed.** An idle server and matching counters show only that nobody else used it during these windows. Another project on this Mac (QuotaShift) has used this server heavily in the past, and one of its processes was running during this session (with no open connection to gpu-node-1). Before G07, confirm that no other experiment will use gpu-node-1 during the run, or accept the counter-delta check as the contamination guard.
- Prefix caching is on and was not reset. Latencies therefore reflect a warm, shared cache, which affects latency only, not outputs. E0 will see the same state.

## 8. Throughput and per-role consumption

Measured at concurrency 8. Basis: the dev namespace under E0 settings (`v1d2_sjs`, 162 calls); the smoke confirms it.

| | Dev (162 calls) | Smoke (54 calls) |
|---|---:|---:|
| Wall-clock | 68 s | 28 s |
| Completed calls/s | 2.38 | 1.93 |
| Input tokens/s (wall) | 1,874 | 1,524 |
| Output tokens/s (wall) | 295 | 256 |
| Per-call latency p50 / p95 | 2.71 / 5.36 s | 2.65 / 6.19 s |

Per role (dev, mean input / mean output tokens, latency p50):

| Role | math | code | qa |
|---|---|---|---|
| single | 247 / 147, 2.7 s | 305 / 145, 3.2 s | 1,609 / 108, 2.7 s |
| planner | 280 / 106, 2.3 s | 337 / 132, 3.1 s | 1,658 / 189, 4.5 s |
| executor | 370 / 98, 2.2 s | 451 / 152, 3.5 s | 1,799 / 114, 2.7 s |
| verifier | 441 / 47, 1.0 s | 552 / 53, 1.4 s | 1,809 / 59, 1.2 s |

Per-run latency by domain (dev, p50 / p95): math 5.4 / 14.0 s, code 7.2 / 11.3 s, qa 6.7 / 10.8 s. The largest output was 318 tokens.

## 9. E0 requirements (ESTIMATE)

The estimates combine the measured per-role/domain output means and latencies above with the measured base-prompt tokens of all 60 pilot tasks (§4), plus the measured upstream output as executor/verifier input. All terminations are assumed `completed` (0% invalid under server_json_schema), so call counts are at their maximum.

| | Runs | LLM calls | Input tokens | Output tokens | Sequential (Σ call p50) | Concurrency 8 |
|---|---:|---:|---:|---:|---:|---:|
| **Baseline E0** (60 × B0–B3 × 3) | 720 | 1,620 | ≈1.23 M | ≈0.20 M | ≈74 min | **≈11–14 min** (2.38–1.93 calls/s) |
| **Identity replay** (B3, planner→executor: executor + verifier) | 180 | 360 | ≈0.32 M | ≈0.03 M | ≈12 min | **≈2.5–3 min** |
| Total | 900 | 1,980 | ≈1.55 M | ≈0.23 M | ≈86 min | ≈14–17 min |

- **B1 samples = 3.** This is B3's measured median calls per run (3, and the maximum is 3), as the runbook requires. It matches the draft.
- The sequential figure sums per-call p50 latencies measured under concurrency 8, so it is an upper-ish bound for true concurrency 1.
- HumanEval scoring adds ~0.2 s per code run (Docker, cap 4), which is negligible.

## 10. G07–G08 execution blocks (recalibrated; NOT authorized)

| Block | Task | Recalibrated ETA | Needs |
|---|---|---:|---|
| G07a | Prepare: copy v1-draft.2 verbatim → `v1` (status `qualified`); new `e0_pilot.yaml` from the draft (`draft: false`, `prompt_set: v1`, model `qwen2.5-7b-vllm-node1.yaml`, `output_policy: server_json_schema`, D-031 sampling, B1 samples 3); validate + dry run; tests | 10–15 min | approval |
| G07b | E0 baseline: 720 runs, concurrency 8, with a counter-delta traffic check | 15–25 min | **explicit G07 authorization**; confirmation that gpu-node-1 is dedicated |
| G07c | Identity replays: B3 planner→executor, 180 runs / 360 calls | 5–10 min | same |
| G07d | Audit, reevaluate, metrics (`--subset heldout_qualification` primary), output-format | 5–10 min | — |
| G08 | Statistical analysis and the Gate G3 audit table | 20–40 min | G07 |

Total G07: **35–60 min** including buffer. G08 is unchanged at 20–40 min.

## 11. Decisions and changes made in this block

- **D-031:** `SamplingConfig.top_k` and `repetition_penalty` are added (optional; sent only when set; dropped from the hash when unset, so every existing namespace keeps its hash, which is tested). Sampling is pinned to the model's generation_config, `max_tokens` is 768, and a new pinned model config `configs/models/qwen2.5-7b-vllm-node1.yaml` is used. The old `qwen2.5-7b-vllm.yaml` (bfloat16 / 8192, both wrong for this server) and all drafts are kept unchanged.
- **D-032:** prompt set `v1-draft.2` is the G03 result, and `output_policy: server_json_schema` is the E0 policy.
- **D-033:** LLM-as-a-Verifier is recorded as a future reference only. E0 is unchanged.
- **Non-draft configs (new files):** `p3_prompt_dev_v1d1.yaml`, `p3_prompt_dev_v1d2.yaml`, `p3_prompt_dev_v1d2_sjs.yaml`, `p3_smoke_real.yaml`. The drafts are untouched (D-029).
- **Tests:** 228 passed, 0 failed (226 + 2 for D-031), including the 14 Docker tests. Lint and format are clean.

## 12. Remaining research risks

1. **Ceiling and low-n.** Dev and smoke TSR (0.5–0.8) are on 6 tasks per domain. Not evidence, and no claim about baseline ordering is supported.
2. **Verifier weakness.** The verifier flagged an error but returned the same wrong answer (GSM8K). B3 may add little over B2, which matters for interpreting E0 and for E5 recovery headroom.
3. **Constrained decoding is a confound.** `server_json_schema` changes the decoding process for every condition equally (D-028). It must be reported as part of the protocol and is not comparable to unconstrained results.
4. **Context headroom on HotpotQA.** The worst case is 3,992/4,096 at 768. P4 fault injections that lengthen messages (for example appended distractors) can overflow. P4 operators must respect a token budget or the overflow must be reported as `context_length`. Main-candidate QA lengths are unmeasured.
5. **Shared server.** Dedicated access is not confirmed (§7). Prefix caching makes latency depend on history.
6. **`max_num_seqs` unknown.** The concurrency-8 measurement is far below any plausible default, so it does not affect E0.
7. **Seed determinism under batching.** Same-seed identity held for a single request (P3). Under concurrent batching, the floating-point nondeterminism of float16 kernels can still make identity replays diverge. This is the noise floor E0 replays measure (D-025), so it is a measurement target, not a blocker.
8. **Novelty drift.** Re-run the literature search before P6, including LLM-as-a-Verifier (D-033).
