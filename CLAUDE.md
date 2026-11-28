# CLAUDE.md — AgentFailBench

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
- `uv run agentfailbench doctor [--probe] | manifest validate -c CFG | experiment run -c CFG [--backend mock] [--dry-run] [--limit N] | experiment resume -c CFG | audit -c CFG`
- Config paths are relative to the repo root. Output goes to `results/raw/<name>/<config_hash[:12]>/`.

## Layout notes
- `evaluators/` is the only package allowed to load References (enforced by `tests/research/test_isolation.py`).
- `ChainWorkflow.resume_from` is the counterfactual-replay hook. Injection operators (P4) plug in as transforms.
- Prompts live in `src/agentfailbench/agents/prompts/*_v0.txt`. These are skeletons, not research prompts. Editing one changes the config hash.
