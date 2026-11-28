.PHONY: sync test lint format smoke dry-run audit

sync:
	uv sync

test:
	uv run pytest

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
