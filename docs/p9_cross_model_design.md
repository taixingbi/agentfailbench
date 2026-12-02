# P9-B01: cross-model generalization design (preparation only)

Date: 2026-12-02. **Status of live cross-model validation: BLOCKED.**

## Why it is blocked (and nothing was run)

- **Read-only inspection of gpu-node-1 (2026-12-02):** the HF cache holds only `Qwen/Qwen2.5-7B-Instruct` (15 GB) and `BAAI/bge-m3`, which is an embedding model and not a generator. No alternative generative model is available locally.
- **Authorization limits:** downloading new weights, using gpu-node-2, using AWS Bedrock and using paid APIs are all excluded tonight.
- **Result:** no cross-model evidence exists, and none is reported.

## Planned design (for a future authorization)

| Factor | Levels |
|---|---|
| Model families | Qwen2.5-7B-Instruct (existing); a second open family of similar size (e.g. Llama-3.1-8B-Instruct or Mistral-7B-Instruct, to be served by vLLM after an authorized download); a managed model via AWS Bedrock (future backend) |
| Agent configuration | **Homogeneous:** one model for all roles. **Heterogeneous:** a different verifier model with the planner and executor fixed (role → model map) |
| Reuse of frozen upstream messages | **Primary:** alternative verifiers are evaluated on the *frozen* P7/P8 executor candidates (identity, placebo and fault branches) via `ChainWorkflow.resume_from`. Only the verifier model changes, so verifier effects are separated from upstream variation at the cost of one call per branch |
| Tasks | P8 split (dev for prompt/format qualification of the new model; eval for estimates). P7 tasks only as a labelled re-use of frozen upstream messages |
| Estimands | (i) verifier C→I / I→C and detection AUROC per model on identical candidates; (ii) H1-style fault-vs-placebo contrasts at L2 per verifier model (exploratory replication); (iii) homogeneous vs heterogeneous chain accuracy and cost |

## Backend adapters (designed, not implemented)

- **Contract:** `models/client.py::ModelClient` (`generate(messages, sampling, request_id) -> ModelResponse`, `aclose()`).
- **Second vLLM model:** no code needed. Add a new model config (`configs/models/<model>-vllm.yaml`) with its own `base_url_env`, revisions and serving record. The new config hash isolates its namespaces.
- **Bedrock adapter (future):** `BedrockConverseClient(ModelClient)`. Planned behaviour:
  - map `ChatMessage` to the Converse `messages` / `system` fields;
  - map sampling (temperature, top_p, maxTokens). `seed`, `top_k` and `repetition_penalty` are model-dependent and recorded as unsupported when absent;
  - use `usage.inputTokens` / `outputTokens` → `Usage(source="server_reported")`;
  - leave structured output to `strict_json` (no `server_json_schema`);
  - take credentials from env/profile only, never from files.
- **Required qualification before use:** the runbook G01–G06 analogue (identity, seed honouring, usage accounting, invalid-output rate ≤ 5% on dev).
- **Heterogeneous chains** need a per-role model map in `ExperimentConfig`. The plan is to add `role_models: {verifier: <model config>}`, hash-neutral when absent. Not implemented tonight.

## Manifest draft

| Field | Value |
|---|---|
| study | `xmodel-v0` (draft) |
| tasks | `data/manifests/p8_split.json` (dev / eval) |
| upstream | frozen P8 `p8_b3` reps 0–1 candidates; frozen P7 L2 branches (labelled) |
| verifier models | [Qwen2.5-7B (reference), <second open model>, <Bedrock model>] |
| per-branch calls | 1 (verifier only) |
| status | `BLOCKED`: no alternative model available; requires download / Bedrock authorization |
