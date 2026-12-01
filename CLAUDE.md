# CLAUDE.md — MultiAgentFailBench

A research-first benchmark for controlled failure injection and budget-constrained recovery in multi-agent LLM workflows. The work runs under phase gates (P0–P11). Current status is in `docs/progress.md`, and decisions are in `docs/decisions.md`.

## Hard rules
- Do not move to the next phase without a passed gate and a completion report in `docs/progress.md`.
- No GPU workloads, model downloads, cloud resources or remote-host changes without explicit approval.
- Never fabricate results, citations, URLs or logs. Tag literature claims with [FT], [PFT], [ABS] or [SR].
- Agents never see `Reference` data or injection metadata. Only `evaluators/` may load references.
- Messages are immutable. Injection produces new messages with new hashes.
- Usage is labeled `server_reported`, `estimated` or `unavailable`, and these are never mixed silently.
- HumanEval code runs only inside the validated Docker sandbox.
- No LangChain, LangGraph or AutoGen in core code.
- Frozen manifests are never edited. Fix a bug by creating a new versioned manifest and preserving the old results.
- Do not commit large data, traces, weights, `.env` or endpoint URLs.

## Commands
- `uv sync`, `make test` (offline; a socket guard fails any network use), `make lint`, `make format`
- `uv run multiagentfailbench doctor [--probe] | manifest validate -c CFG | experiment run -c CFG [--backend mock] [--dry-run] [--limit N] | experiment resume -c CFG | audit -c CFG`
- `uv run multiagentfailbench experiment replay -c CFG --condition C --edge planner-executor [--reps N] | experiment reevaluate -c CFG | experiment metrics -c CFG [--qualify-condition C]`, `make smoke-p3`
- Audit a namespace with the same `--backend` flag it was run with: the flag is part of the config hash.
- `experiment output-format -c CFG`, `experiment metrics -c CFG --subset heldout_qualification`, `datasets prompt-dev-split`. Configs with `draft: true` run only with `--dry-run` or `--backend mock`. GPU steps: `docs/gpu_qualification_runbook.md`.
- `uv run multiagentfailbench datasets fetch|verify|normalize|sample|build-split|inspect|mast-summary`, `evaluators validate-humaneval`
- `make test-fast` skips Docker and data tests. Use `pytest -m docker` on any new host before scoring HumanEval.
- Config paths are relative to the repo root. Output goes to `results/raw/<name>/<config_hash[:12]>/`.

## Layout notes
- `evaluators/` is the only package allowed to load References (enforced by `tests/research/test_isolation.py`).
- `ChainWorkflow.resume_from` is the counterfactual-replay hook. Injection operators (P4) plug in as transforms.
- Raw / normalized data and splits are git-ignored. Only `data/manifests/*.json` and `configs/datasets/*.yaml` (pins + sha256) are committed.
- The main manifest is a CANDIDATE until P6. Never filter main tasks using model outcomes.
- MAST (`observational/`) is never mixed with controlled task sets.
- Prompts live in `src/multiagentfailbench/agents/prompts/*_v0.txt`. These are skeletons, not research prompts. Editing one changes the config hash.
