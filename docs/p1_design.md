# P1 Implementation Design — Research Infrastructure

Status: **DESIGN ONLY.** No code has been written. Gate G1 criteria are those in the master plan, §6.

## 1. Scope of P1

P1 builds only what G1 needs and what P2/P3 will build on directly:

- Schemas: task, reference, message, trace event, fault spec and result, run result.
- Model clients: OpenAI-compatible (vLLM) and a deterministic mock.
- Trace writer and reader, plus a replay loader.
- Config loading with explicit validation and hashing.
- A minimal CLI: `doctor`, `manifest validate`, `experiment run --backend mock`, `experiment run --dry-run`.
- Tests: unit and integration, all offline.

**Not in P1:**
- Agents beyond a mock-driven Chain skeleton (P3).
- Dataset loaders (P2).
- Injection operators (P4).
- Recovery, Star/Graph, analysis.

## 2. Minimum repository structure for P1

```text
pyproject.toml   uv.lock   Makefile   .gitignore   .env.example   README.md   CLAUDE.md
configs/models/{mock.yaml, qwen2.5-7b-vllm.yaml}
configs/experiments/smoke.yaml
src/multiagentfailbench/
  __init__.py
  canonical.py          # canonical JSON + sha256 (one place, used everywhere)
  config.py             # pydantic config models, load + hash, strict (extra="forbid")
  schemas/{task.py, message.py, trace.py, fault.py, result.py}
  models/{client.py, openai_compat.py, mock_client.py, errors.py, usage.py}
  tracing/{writer.py, reader.py}
  orchestration/{termination.py, chain.py}   # chain = mock-driven skeleton only
  cli.py
tests/unit/  tests/integration/  tests/research/
```

Modules are created only when they hold real code.

## 3. Dependencies

Python 3.11 (Homebrew 3.11.14 is available; uv will pin it in `.python-version`).

| Group | Packages | Why |
|---|---|---|
| runtime | `pydantic>=2.7`, `httpx>=0.27`, `pyyaml`, `typer` | Schemas, HTTP client, configs, CLI |
| data (P2) | `pyarrow`, `pandas`, `huggingface_hub` | Pinned-revision file download; no `datasets` lib needed |
| analysis (P10) | `numpy`, `scipy`, `statsmodels`, `matplotlib` | Added when used |
| dev | `pytest`, `pytest-asyncio`, `ruff`, `respx` (httpx mocking) | Offline tests |

No LangChain, LangGraph or AutoGen. No `openai` SDK either: raw `httpx` keeps retries, timeouts and usage parsing fully under our control and visible.

## 4. Data schemas (Pydantic v2, `frozen=True`, `extra="forbid"`)

```python
SCHEMA_VERSION = "0.1.0"

class Task(BaseModel):                 # agent-visible
    schema_version: str
    task_id: str                       # "gsm8k_test_000001"
    dataset: Literal["gsm8k","humaneval","hotpotqa"]
    dataset_revision: str              # pinned HF sha
    domain: Literal["math","code","qa"]
    split: str
    input: str                         # rendered agent-visible text (HotpotQA: question + pinned context)
    metadata: dict[str, str|int]       # source_id, etc. Never answer-bearing
    evaluator_type: str
    reference_id: str                  # opaque pointer

class Reference(BaseModel):            # hidden; separate file + separate loader
    reference_id: str
    answer: str | None
    tests: str | None                  # HumanEval
    supporting_facts: list[tuple[str,int]] | None
    extra: dict

class Message(BaseModel):
    schema_version: str
    message_id: str; run_id: str
    sender: Role; receiver: Role
    message_type: Literal["plan","candidate","verdict","final"]
    sequence: int
    content: PlanContent | CandidateContent | VerdictContent   # discriminated union
    parent_message_ids: tuple[str, ...]
    content_hash: str                  # sha256(canonical_json(content)), validated on construction

class TraceEvent(BaseModel):
    schema_version: str
    run_id: str; task_id: str; event_id: str
    parent_event_ids: tuple[str, ...]
    event_type: EventType              # run_start, agent_invocation, model_response, message_created,
                                       # message_delivered, fault_injected, tool_invocation, tool_response,
                                       # recovery_decision, budget_update, termination, evaluation
    agent_role: Role | None
    sequence: int                      # strictly increasing per run
    timestamp_ns: int                  # wall clock; plus monotonic_ns for latency
    monotonic_ns: int
    payload: dict
    config_hash: str

class Usage(BaseModel):
    input_tokens: int | None; output_tokens: int | None
    source: Literal["server_reported","estimated","unavailable"]   # never silently mixed

class FaultSpec / InjectionResult   # exactly as plan §10.3–10.4; defined now, used in P4
class RunResult(BaseModel):
    run_id; task_id; condition_id; config_hash
    termination_reason: TerminationReason   # success, rejected, budget_exhausted, invalid_output,
                                            # tool_failure, model_failure, timeout, max_steps
    final_answer: str | None
    usage_totals: Usage; agent_calls: int; latency_ms: float
```

**Isolation rule, enforced by structure:**
- `Reference` objects live in `data/normalized/<ds>/references.jsonl`. Only `evaluators/` can load them, through `ReferenceStore`.
- The agent context builder accepts only `Task` and `Message`.
- A research test greps every serialized agent prompt in the mock runs for reference strings and for injection-metadata keys.

**Canonical serialization:** `json.dumps(obj, sort_keys=True, separators=(",",":"), ensure_ascii=False)` on `model_dump(mode="json")`. Hashes always come from this canonical form.

## 5. Model client contract

```python
class SamplingConfig(BaseModel):
    temperature: float; top_p: float; max_tokens: int; seed: int | None; stop: tuple[str,...] = ()

class ModelResponse(BaseModel):
    request_id: str; model_id: str; text: str
    finish_reason: Literal["stop","length","error",...]
    usage: Usage; latency_ms: float
    transport_attempts: int            # logged; semantic retries are never done here
    raw: dict                          # server JSON for audit

class ModelError(Exception):           # typed, never swallowed
    kind: Literal["timeout","connection","http_4xx","http_5xx","malformed_response",
                  "context_length","empty_output"]

class ModelClient(Protocol):
    async def generate(self, messages: list[ChatMessage], sampling: SamplingConfig,
                       request_id: str) -> ModelResponse: ...
```

- **`OpenAICompatClient`:**
  - Calls `/v1/chat/completions` through `httpx.AsyncClient` with an explicit timeout.
  - Transport retries are **off by default**. If they are enabled by config, a fixed count is applied to connection and 5xx errors only, and every attempt is logged.
  - Usage comes from the response's `usage` field. If it is missing, `source="unavailable"`. Tokens are never estimated silently.
  - `finish_reason="length"` is returned as-is, and the orchestrator decides how to treat it.
- **`MockClient`:** deterministic. Responses come from a script keyed by `(role, task_id, call_index)` or by a hash function. It can be configured to raise each `ModelError` kind, return malformed JSON, or hit `length`. It reports `usage.source="estimated"` with a whitespace-token count, clearly labeled.
- An endpoint probe (`doctor`) reads `/v1/models` and records the served model ID. It never sends prompts.

## 6. Orchestration contract

```python
class Agent(Protocol):
    role: Role; prompt_version: str; prompt_hash: str
    def build_context(self, task: Task, inbox: Sequence[Message]) -> list[ChatMessage]   # visibility policy lives here
    def parse(self, response: ModelResponse) -> MessageContent | ParseFailure

class Limits(BaseModel):
    max_agent_calls: int; max_duration_s: float; max_tool_calls: int; max_recovery_attempts: int

class Workflow(Protocol):
    async def run(self, task: Task, ctx: RunContext) -> RunResult
    async def resume_from(self, trace: Trace, at_message_id: str,
                          transform: Callable[[Message], Message] | None, ctx: RunContext) -> RunResult
```

- `RunContext` carries the client, limits, trace writer, config hash and seed.
- Every exit path goes through `terminate(reason)`, which writes exactly one `termination` event.
- `resume_from` is the counterfactual-replay hook. It loads stored upstream messages verbatim, optionally applies a transform (the injection engine in P4, or a placebo), and continues downstream. The transform is the only place messages change. Originals are frozen objects, and the transform returns a new `Message` with a new hash and `parent_message_ids` pointing to the original.

## 7. Testing strategy (G1)

| Layer | Tests |
|---|---|
| unit | Schema round-trips; `extra="forbid"` rejection; hash stability across key orders; message immutability; `content_hash` mismatch rejected; config validation errors on unknown keys and bad ranges; ModelError classification for each HTTP/transport case (via `respx`); usage `source` labeling; termination on each limit |
| integration | Mock Chain end-to-end → trace JSONL → reader → identical replay. `resume_from` with an identity transform reproduces downstream messages under the mock. Interrupted run plus resume skips completed run IDs. Duplicate run ID is rejected. A model failure yields a `model_failure` terminal state, never `success` |
| research | No reference strings in agent-visible contexts. No fault or injection keys in agent-visible contexts. The upstream state is byte-identical between paired branches. Each config hash matches the manifest |

`make test` runs everything offline. CI-style rule: no test may open a network socket except to `respx`.

## 8. Estimated resources

**P1–P2: CPU only, on this Mac.**

**P3+ GPU** (estimates, not measurements; to be measured in the P3 smoke test):

| Item | Qwen2.5-7B-Instruct, bf16, 1×3090 | Mistral-7B-Instruct-v0.3, bf16, 1×3090 |
|---|---|---|
| Weights | ≈15.2 GB | ≈14.5 GB |
| KV per token | 28 layers × 4 KV heads × 128 × 2 × 2 B ≈ 56 KB | 32 × 8 × 128 × 2 × 2 B ≈ 128 KB |
| KV room at `gpu_memory_utilization=0.90` | ≈5–6 GB → ~95k tokens | ≈6 GB → ~45k tokens |
| Recommended `max_model_len` | 8192 | 8192 (32k is native but not needed) |

**Token-volume estimates** (assumed ~1.2k input / ~350 output tokens per call; HotpotQA context adds ~1.5k input):

| Stage | Runs/branches | Calls (est.) | Output tokens (est.) |
|---|---:|---:|---:|
| P3 smoke | 6 tasks × 4 baselines | ~50 | ~20k |
| E0 pilot | 720 | ~1.8k | ~0.6M |
| P5 pilot | 1,800 branches (replay shares upstream) | ~3k | ~1M |
| Main E1–E3 as specified | 18,000 branches × 2 models | ~30k per model | ~10M per model |

Throughput on a 3090 with vLLM batching is **unmeasured**. If aggregate decode is ~1k tok/s, the main E1–E3 matrix is roughly 3–4 GPU-hours per model. Latency experiments (E6) need dedicated, unshared GPU time.

**Disk:** this host has ~24 GB free (89% used). Do not place model weights here.
