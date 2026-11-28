.PHONY: sync test test-fast lint format smoke dry-run audit data validate-humaneval

sync:
	uv sync

test:
	uv run pytest

test-fast:  ## no Docker, no raw datasets
	uv run pytest -m "not docker and not requires_data"

data:  ## fetch (network) + verify + normalize + sample + materialize splits
	uv run agentfailbench datasets fetch
	uv run agentfailbench datasets normalize
	uv run agentfailbench datasets sample --seed 42
	uv run agentfailbench datasets build-split --split pilot
	uv run agentfailbench datasets build-split --split main_candidate

validate-humaneval:  ## Docker sandbox: 164 canonical (+) and 164 stub (-) controls
	uv run agentfailbench evaluators validate-humaneval

lint:
	uv run ruff check src tests
	uv run ruff format --check src tests

format:
	uv run ruff format src tests
	uv run ruff check --fix src tests

smoke:
	uv run agentfailbench experiment run --config configs/experiments/smoke.yaml --backend mock

dry-run:
	uv run agentfailbench experiment run --config configs/experiments/smoke.yaml --dry-run

audit:
	uv run agentfailbench audit --config configs/experiments/smoke.yaml --backend mock
