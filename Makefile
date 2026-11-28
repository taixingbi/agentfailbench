.PHONY: sync test test-fast lint format smoke smoke-p3 dry-run audit data validate-humaneval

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

smoke-p3:  ## mock: B0/B1/B2/B3/B3-fallback, identity replay, metrics, audit
	uv run agentfailbench experiment run -c configs/experiments/smoke_p3.yaml --backend mock
	uv run agentfailbench experiment replay -c configs/experiments/smoke_p3.yaml --backend mock --condition b3_planner_executor_verifier --edge planner-executor
	uv run agentfailbench experiment metrics -c configs/experiments/smoke_p3.yaml --backend mock --qualify-condition b3_planner_executor_verifier > /dev/null
	uv run agentfailbench audit -c configs/experiments/smoke_p3.yaml --backend mock > /dev/null
