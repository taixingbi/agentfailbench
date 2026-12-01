.PHONY: sync test test-fast lint format smoke smoke-p3 dry-run audit data validate-humaneval

sync:
	uv sync

test:
	uv run pytest

test-fast:  ## no Docker, no raw datasets
	uv run pytest -m "not docker and not requires_data"

data:  ## fetch (network) + verify + normalize + sample + materialize splits
	uv run multiagentfailbench datasets fetch
	uv run multiagentfailbench datasets normalize
	uv run multiagentfailbench datasets sample --seed 42
	uv run multiagentfailbench datasets build-split --split pilot
	uv run multiagentfailbench datasets build-split --split main_candidate

validate-humaneval:  ## Docker sandbox: 164 canonical (+) and 164 stub (-) controls
	uv run multiagentfailbench evaluators validate-humaneval

lint:
	uv run ruff check src tests
	uv run ruff format --check src tests

format:
	uv run ruff format src tests
	uv run ruff check --fix src tests

smoke:
	uv run multiagentfailbench experiment run --config configs/experiments/smoke.yaml --backend mock

dry-run:
	uv run multiagentfailbench experiment run --config configs/experiments/smoke.yaml --dry-run

audit:
	uv run multiagentfailbench audit --config configs/experiments/smoke.yaml --backend mock

smoke-p3:  ## mock: B0/B1/B2/B3/B3-fallback, identity replay, metrics, audit
	uv run multiagentfailbench experiment run -c configs/experiments/smoke_p3.yaml --backend mock
	uv run multiagentfailbench experiment replay -c configs/experiments/smoke_p3.yaml --backend mock --condition b3_planner_executor_verifier --edge planner-executor
	uv run multiagentfailbench experiment metrics -c configs/experiments/smoke_p3.yaml --backend mock --qualify-condition b3_planner_executor_verifier > /dev/null
	uv run multiagentfailbench audit -c configs/experiments/smoke_p3.yaml --backend mock > /dev/null
