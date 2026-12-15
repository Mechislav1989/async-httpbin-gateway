.PHONY: install-dev-deps fmt lint typecheck test local-run

install-dev-deps:
	uv sync

fmt:
	uv run ruff format src tests
	uv run ruff check --fix src tests

lint:
	uv run ruff check src tests

typecheck:
	uv run mypy src

test:
	uv run pytest -v

local-run:
	uv run uvicorn src.main:create_app --factory --host 0.0.0.0 --port 8000 --reload
