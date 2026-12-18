.PHONY: demo report report-check eval-gate test coverage security lessons lint format typecheck validate-rules eval-retrieval check clean

demo:
	uv run attest evaluate --scenario scenarios/demo-bank-cv-screening --out build/demo
	uv run attest verify-ledger --ledger build/ledger.jsonl

test:
	uv run pytest -q

coverage:
	uv run pytest -q --cov-report=xml:coverage.xml --cov-report=html:build/htmlcov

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

lessons:
	uv run python tools/lessons.py check

eval-retrieval:
	uv run python tools/eval_retrieval.py

report:
	uv run python -m attest.evals --out evaluation/report.json --runs 5
	uv run python tools/build_report.py --report evaluation/report.json --out-dir docs

report-check:
	uv run python tools/build_report.py --report evaluation/report.json --out-dir docs --check

eval-gate:
	uv run python -m attest.evals --check --runs 3

check: lint typecheck validate-rules lessons eval-gate report-check security test demo

clean:
	rm -rf build .pytest_cache .ruff_cache .mypy_cache coverage.json coverage.xml
