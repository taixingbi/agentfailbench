# GPU qualification runbook (G01–G08)

Status: **PREPARED, NOT EXECUTED.** No endpoint has been contacted. Every block below needs explicit authorization, and G07 (full E0) needs its own authorization after the G05/G06 report.

**Topology.** The GPU host only serves the model (vLLM, OpenAI-compatible API). This Mac stays the orchestration and scoring host. Traces, results and the HumanEval Docker sandbox all stay here, so the GPU host needs no Docker, repository, data or references. Claude does not log in to or change the GPU host. The commands in §2 are for **you** to run there.

**Secrets.** Endpoint URLs and API keys live only in environment variables (`AFB_QWEN_BASE_URL`, `AFB_VLLM_API_KEY`) or a git-ignored `.env`. They never go in configs, docs, traces or commits. `doctor` reports whether a variable is set, never its value.

## 1. Serving-record checklist

Fill this in from the outputs in §2 and send it back. Values go into `configs/models/qwen2.5-7b-vllm.yaml`, except the URL, which goes in env only. A new model config means a new config hash, as intended.

| # | Item | Value | How it is checked |
|---|---|---|---|
| 1 | Endpoint URL | *(env only, not written down)* | `AFB_QWEN_BASE_URL`, e.g. `http://localhost:8000/v1` via an SSH tunnel |
| 2 | Served model ID | | `GET /v1/models` → `data[].id` |
| 3 | Exact model revision (40-hex HF commit) | | HF cache `refs/main` or the `--revision` used |
| 4 | Tokenizer revision | | `--tokenizer-revision` if set, else the same as #3 |
| 5 | GPU model and VRAM | | `nvidia-smi --query-gpu=name,memory.total` |
| 6 | Driver / CUDA | | `nvidia-smi` |
| 7 | vLLM version | | `GET /version` or `python -c 'import vllm; print(vllm.__version__)'` |
| 8 | Precision / dtype (quantization: none) | | `--dtype` in the serve command, server log |
| 9 | `max_model_len` | | `GET /v1/models` → `max_model_len`; serve args |
| 10 | Max concurrency (`--max-num-seqs`) | | serve args |
| 11 | Prefix caching on/off | | `--enable-prefix-caching` / server log |
| 12 | Chunked prefill on/off | | `--enable-chunked-prefill` / server log |
| 13 | Structured output support (`response_format` json_schema) and backend | | G01 probe P4 |
| 14 | Seed support (per-request `seed` honoured) | | G01 probe P3 |
| 15 | Token accounting (`usage` returned) | | G02 probe P5 → `server_reported` |
| 16 | Request cancellation behaviour | | G02 probe P6 |
| 17 | Background inference traffic (other users / jobs) | | `/metrics` running/waiting gauges at rest; your confirmation |
| 18 | `generation_config.json` defaults (temperature, top_p, top_k, repetition_penalty) | | file at revision #3, needed to settle the UNVERIFIED sampling values in `e0_pilot.draft.yaml` |
| 19 | Serve command line, verbatim | | `ps` output |

## 2. Commands for you to run on the GPU host (read-only)

```bash
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
nvidia-smi                                    # CUDA version, other processes on the GPU
python -c 'import vllm, torch; print(vllm.__version__, torch.__version__, torch.version.cuda)'
ps -eo args | grep -E 'vllm|api_server' | grep -v grep      # serve command line, verbatim
# Model / tokenizer revision from the HF cache (adjust HF_HOME if set):
cat ~/.cache/huggingface/hub/models--Qwen--Qwen2.5-7B-Instruct/refs/main; echo
ls  ~/.cache/huggingface/hub/models--Qwen--Qwen2.5-7B-Instruct/snapshots/
cat ~/.cache/huggingface/hub/models--Qwen--Qwen2.5-7B-Instruct/snapshots/*/generation_config.json
# Against the local server (adjust port; add -H "Authorization: Bearer $KEY" if --api-key is set):
curl -s localhost:8000/version
curl -s localhost:8000/v1/models
curl -s localhost:8000/metrics | grep -E '^vllm:(num_requests_running|num_requests_waiting|gpu_cache_usage_perc|prefix_cache)'
```

If the server is only reachable through SSH, run a tunnel on the Mac: `ssh -N -L 8000:localhost:8000 <gpu-host>`, then set `AFB_QWEN_BASE_URL=http://localhost:8000/v1` in the shell or in `.env`.

## 3. Blocks (prepared, not executed)

ETAs are preliminary. G07 is deliberately unestimated until G05 has measured it.

| Block | Task | Prelim. ETA | Needs | Output / exit criterion |
|---|---|---:|---|---|
| G01 | Endpoint probe and serving qualification | 10–20 min | endpoint, §1 record | `doctor --probe` lists the model; model config pinned (#3, #4, vLLM version); probes P1–P4 recorded |
| G02 | Minimal inference and usage-accounting checks | 10–20 min | G01 | P5–P7 recorded; usage `server_reported` on 100% of calls, or the gap labelled |
| G03 | Prompt development on the prompt-dev subset | 30–90 min | G02 | `p3_prompt_dev.draft.yaml` copied to a non-draft config; at most 3 revisions after v1-draft.1; each one logged in `prompts/CHANGELOG.md` with measured rates |
| G04 | Output-format and parsing assessment | 15–30 min | G03 | `experiment output-format` on the dev namespace; policy chosen by the D-028 rule |
| G05 | 24-run real-model smoke | 20–40 min | G04 | 6 tasks (2 per domain, from the prompt-dev subset) × B0–B3 × 1 rep; audit ok; manual trace review |
| G06 | Smoke audit and E0 runtime recalibration | 10–20 min | G05 | measured calls / tokens / latency / throughput; B1 k fixed from B3's median calls; E0 estimate |
| G07 | Full E0 (720 runs) | **TBD after G05** | **explicit authorization** | `e0_pilot.yaml` (non-draft, qualified prompts) run, audited, metrics on `heldout_qualification` |
| G08 | Statistical analysis and Gate G3 audit | 20–40 min | G07 | G3 table in `docs/progress.md` |

### G01/G02 probes (from the Mac, once authorized)

Each probe is one or two short requests (`max_tokens` ≤ 64), sent to the endpoint only. No task data is sent.

| Probe | Request | Pass criterion |
|---|---|---|
| P1 reachability | `uv run multiagentfailbench doctor --probe` | `served_models` contains the configured `model_id` |
| P2 model identity | `GET /v1/models` | id and `max_model_len` match §1 |
| P3 seed | the same prompt twice at temperature 0.7, same `seed`, then once with another seed | identical text for the same seed. If it differs, record "seed not deterministic" (it affects the replay noise floor, D-025, but does not block) |
| P4 structured output | one request with `response_format` = `AgentSpec.response_format()` for the verifier | HTTP 200 and a schema-valid JSON body means `server_json_schema` is available. A 4xx means it is unavailable, and `strict_json` is the only policy |
| P5 usage | any request | `usage.prompt_tokens` / `completion_tokens` present |
| P6 cancellation | one request with `max_tokens` 2048 and a 1 s client timeout, then read `/metrics` | `num_requests_running` returns to its baseline. Record whether aborted requests keep generating, because they would inflate the load during runs that time out |
| P7 truncation | a request with `max_tokens` 8 | `finish_reason == "length"` is reported |

### G05/G06: measured before any G07 estimate

Measured from the smoke traces, not assumed:

- input and output tokens per call (by role and domain)
- calls per task (by condition)
- model latency p50/p95 per call
- effective throughput (completed calls per minute at `max_concurrency`)
- parsing failure, schema violation, empty response and truncation rates (`experiment output-format`)
- estimated full-E0 runtime = measured calls/run × 720 runs × measured s/call ÷ concurrency, labelled ESTIMATE

`e0_pilot.yaml` is made from the draft only after G06. The changes are `draft: false`, the qualified `prompt_set`, the measured B1 `samples`, the verified sampling values, the chosen `output_policy`, and a pinned model config. It is a new file with a new config hash. The draft is kept unchanged.

## 4. Stop rules

- Any §1 item that cannot be determined is recorded as `unknown`, never guessed. Items #3, #7 and #13 being unknown blocks G03.
- Background traffic during a measured block (#17) invalidates its latency and throughput numbers. Re-measure, or label them.
- A real-model invalid-output rate above 5% on the dev subset under every available policy means stopping and reporting, not continuing into E0.
- Do not tune on held-out pilot tasks or main-candidate tasks, ever (D-030).
