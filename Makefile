.PHONY: install install-dev test lint type-check format clean deploy local-api

install:
	pip install -e .

install-dev:
	pip install -e ".[dev]"

test:
	python -m pytest tests/unit/ -v --cov=src/atlas --cov-report=term-missing

test-integration:
	python -m pytest tests/integration/ -v --cov=src/atlas --cov-report=term-missing

test-all:
	python -m pytest tests/ -v --cov=src/atlas --cov-report=term-missing

lint:
	python -m ruff check src/ tests/

type-check:
	python -m mypy src/atlas/

format:
	python -m ruff check --fix src/ tests/
	python -m ruff format src/ tests/

check: lint type-check test

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage dist build *.egg-info .aws-sam
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

deploy:
	sam validate
	sam build
	sam deploy

local-api:
	sam build
	sam local start-api
