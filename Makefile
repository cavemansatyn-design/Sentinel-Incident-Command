PYTHON ?= python3.12
VENV ?= .venv
PY := $(VENV)/bin/python

.PHONY: setup up seed test lint e2e benchmark down
setup:
	$(PYTHON) -m venv $(VENV)
	$(PY) -m pip install -r requirements.txt
	npm --prefix apps/web ci
	npm --prefix apps/web run build
up:
	docker compose up --build -d --wait
seed:
	curl --fail-with-body -X POST http://127.0.0.1:8100/api/v1/scenarios -H 'x-sentinel-role: investigator' -H 'Content-Type: application/json' -d '{"fault":"healthy"}'
test:
	$(PY) -m pytest -q
	npm --prefix apps/web run test
lint:
	$(PY) -m ruff check apps packages services scripts tests
	$(PY) -m ruff format --check apps packages services scripts tests
	npm --prefix apps/web run format:check
	npm --prefix apps/web run build
e2e:
	npm --prefix apps/web run build
	@db_path=$$(mktemp -d); trap 'rm -rf "$$db_path"' EXIT; \
	SENTINEL_DB="$$db_path/e2e.sqlite3" SENTINEL_PYTHON="$(abspath $(PY))" npm --prefix apps/web run e2e
benchmark:
	$(PY) -c 'import json; from packages.evaluation.core import evaluate; print(json.dumps(evaluate(42)["summary"], indent=2))'
down:
	docker compose down
