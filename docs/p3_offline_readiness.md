# P3 offline readiness report (O11–O16)

Date: 2026-11-28. Host: this Mac (CPU only). **No real-model inference, GPU, cloud resources or main-candidate tasks were used. Gate G3 is PENDING.**

## Summary

| Item | State |
|---|---|
| P3-B02..B05 (baselines, replay, metrics) | committed `9298c9b` |
| Research prompts | `v1-draft.1`, **unqualified** (D-026). Not tuned, not frozen, effectiveness unknown |
| Output-format policy | candidates ready (`strict_json` default, `server_json_schema`), decision rule set (D-028). **Not selected** |
| E0 config | `configs/experiments/e0_pilot.draft.yaml`, **DRAFT**. Real-model execution is refused by code (D-029) |
| E0 size | **720 runs** (60 × B0/B1-SC/B2/B3 × 3), at most 1,620 calls. A self-refine baseline would make 900 and is excluded (D-027) |
| Pilot split | prompt_dev 18 / heldout_qualification 42 / real_smoke 6 ⊂ dev (D-030) |
| GPU runbook | `docs/gpu_qualification_runbook.md` |
| GPU readiness | **blocked on the endpoint and serving record** (runbook §1) |

## Validation evidence (O16)

| Check | Result |
|---|---|
| Full offline suite (`pytest`) | **226 passed, 0 failed, 0 skipped** (178 before plus 48 new) |
| Docker sandbox tests (`pytest -m docker`) | 14 passed |
| Prompt-contract tests (`tests/unit/test_prompt_contracts.py`) | 33 passed |
| Readiness tests (`tests/integration/test_p3_readiness.py`) | 15 passed (1 needs data/pilot, which is present) |
| Lint (`ruff check`, `ruff format --check`) | clean |
| Existing namespaces | P1 smoke `4a8be566086c` audit ok (18 runs). P3 smoke `70c6016d6e1f` audit ok, and its replay set ok. `make smoke-p3` executed 0 new runs, because the hash is unchanged |
| E0 draft `manifest validate` | valid, 720 planned runs, hash `052ac56572ca…` |
| E0 draft dry run | 720 runs, 180 per condition, 240 per domain. At most 1,620 calls and at most 300 sandbox executions |
| E0 draft against the real backend | refused: `draft config is not authorized for real-model execution`. No namespace created, no client built |
| E0 draft on mock (`--backend mock`, namespace `e6bd5e9047fa`) | 720/720 runs and 180/180 identity replays (B3, planner→executor). 1,980 calls traced and parsed. `audit` ok. `metrics_heldout_qualification.json` covers 42 tasks and 126 runs per condition. `output_format.json` written |
| Prompt-dev mock (`p3_prompt_dev.draft.yaml`) | 72 runs and 162 calls, audit ok (namespace from before `real_smoke` was added. The current hash differs) |
| Prompt-dev split | byte-identical when regenerated; disjoint; union = pilot; no main-candidate IDs |

Mock success rates are infrastructure checks, not research evidence, and are not reported as results.

### Dry-run resource estimate (E0 draft, ASSUMPTIONS)

| Quantity | Estimate | Basis |
|---|---:|---|
| Agent calls (max) | 1,620 | config (B1 k = 3) |
| Input tokens | 1.94 M | assumption: 1,200 per call |
| Output tokens | 0.57 M | assumption: 350 per call |
| Wall clock | 0.56 h | assumption: 10 s per call at concurrency 8 |
| Sandbox executions (max) | 300 | 240 code runs plus 60 pre-verdict candidates in B3 |
| Identity replays (B3) | 180 runs, 360 calls | D-025 |

All of these are placeholders until G05/G06 measure them.

## Open choices that are not settled offline

1. **Prompt qualification (G03).** Real-model measurement on prompt_dev, at most 3 revisions.
2. **Output policy (G04).** The D-028 rule; it depends on probe P4 (`response_format` support).
3. **B1 k.** 3 by design. D-020 sets it to B3's measured median calls (G05).
4. **Sampling values.** temperature 0.7 / top_p 0.8 are **UNVERIFIED**, recalled defaults with no source opened. They must be checked against the pinned `generation_config.json` (runbook §1 #18).
5. **Model pin.** `configs/models/qwen2.5-7b-vllm.yaml` has null `model_revision`, `tokenizer_revision` and `engine_version`.
6. **Self-refine baseline.** In E5 by default. Adding it to E0 (900 runs) needs a workflow and approval (D-027).

## What is needed from you

1. The endpoint, as an env var only: `AFB_QWEN_BASE_URL` (plus `AFB_VLLM_API_KEY` if the server uses one), reachable from this Mac. An SSH tunnel is fine.
2. The outputs of the runbook §2 commands, run by you on the GPU host: GPU and VRAM, vLLM version, the verbatim serve command, the model and tokenizer revision, `generation_config.json`, `/v1/models`, `/version`, and `/metrics` at rest.
3. Confirmation of whether other traffic shares the server during measured blocks.
4. Authorization for G01–G06. G07 (full E0) will be requested separately after the G05/G06 measurements.
