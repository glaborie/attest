.PHONY: demo report test security lint format typecheck validate-rules check clean

demo:
	uv run attest evaluate --scenario scenarios/demo-bank-cv-screening --out build/demo
	uv run attest verify-ledger --ledger build/ledger.jsonl

test:
	uv run pytest -q

security:
	uv run bandit -q -r src -x tests
	uv run pip-audit

lint:
	uv run ruff check .
	uv run ruff format --check .

typecheck:
	uv run mypy src

validate-rules:
	uv run python tools/validate.py

check: lint typecheck validate-rules security test demo

clean:
	rm -rf build .pytest_cache .ruff_cache .mypy_cache coverage.json coverage.xml
