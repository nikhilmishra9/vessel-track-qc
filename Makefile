.PHONY: help install lint format typecheck test test-unit test-integration test-slow sample run clean

PYTHON ?= python3
POETRY ?= poetry

help:
	@echo "Available commands:"
	@echo "  make install         Install dependencies via poetry"
	@echo "  make lint            Run ruff linter"
	@echo "  make format          Run ruff formatter"
	@echo "  make typecheck       Run mypy strict type checks"
	@echo "  make test            Run unit and integration tests (excluding slow)"
	@echo "  make test-slow       Run slow tests (calls real LLM API)"
	@echo "  make sample          Regenerate synthetic sample data and answer key"
	@echo "  make run             Run vtqc against the sample data"
	@echo "  make clean           Clean up build artifacts, cache, and temp files"

install:
	$(POETRY) install --all-extras

lint:
	$(POETRY) run ruff check src tests tools

format:
	$(POETRY) run ruff format src tests tools

typecheck:
	$(POETRY) run mypy

test:
	$(POETRY) run pytest

test-unit:
	$(POETRY) run pytest tests/unit

test-integration:
	$(POETRY) run pytest tests/integration

test-slow:
	$(POETRY) run pytest -m slow

sample:
	$(POETRY) run python tools/generate_sample.py sample_data

run:
	$(POETRY) run vtqc run sample_data/raw_positions_sample.xlsx --out out/

clean:
	rm -rf dist build *.egg-info .pytest_cache .mypy_cache .ruff_cache .vtqc_cache out/
	find . -type d -name __pycache__ -exec rm -rf {} +
