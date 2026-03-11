.PHONY: fmt lint typecheck fix check test

fmt:
	uv run --group dev ruff format src/

lint:
	uv run --group dev ruff check src/

typecheck:
	uv run --group dev pyright src/slrp/

fix:
	uv run --group dev ruff check --fix src/

check: fmt fix lint typecheck

test:
	uv run --group dev pytest
