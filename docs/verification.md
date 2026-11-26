# Verification record

The LangChain and LangGraph release was checked with Python 3.12.14 and Node 24.22.3. Install the pinned Python runtime and npm lockfile to reproduce the local checks.

| Check | Command | Result |
| --- | --- | --- |
| Backend and real HTTP integration | `python -m pytest -q` | 11 passed. This covers all ten live synthetic faults, recovery, rollback, approval concurrency, evidence validation, checkpoint resume, retrieval provenance, SSE replay, and the MCP stdio bridge |
| PostgreSQL checkpoints | `SENTINEL_TEST_POSTGRES_DSN=... python -m pytest -q tests/test_workflow.py -k postgres` | 1 passed against loopback PostgreSQL 16.2. A new saver connection resumed an interrupted attempt without repeating its completed nodes |
| Lint, formatting and frontend build | `make lint` | Ruff, Prettier, TypeScript, and Vite passed |
| UI component checks | `npm --prefix apps/web run test` | 2 passed under Vitest/jsdom |
| ADK runner contract | `PYTHONPATH=. python tests/adk_contract.py` in the ADK environment | Passed using the real runner and an in-process model stub |
| Deterministic incident benchmark | `make benchmark` | Seed 42 reproduced 28/30 for status only and 30/30 for status plus latency |
| Agent graph fixture | `python -m scripts.evaluate_agent` | Offline simulator matched 4/4 fixtures. This measures a small local fixture, with no model inference |
| Playwright | `PW_DISABLE_TS_ESM=1 CHROMIUM_PATH=/usr/bin/chromium npm --prefix apps/web run e2e` with isolated database and loopback proxy bypass | Both workflows reached browser startup and stopped there because Chromium socket creation was denied by the workspace. Exit 1. No screenshots captured |
| Docker Compose boot | No execution | Docker CLI unavailable |
| Authenticated Gemini and Vertex requests | No execution | Requires provider credentials and a configured model |
| Hosted GCP and user pilot | No execution | No cloud resources provisioned and no operator pilot conducted |

The PostgreSQL check verifies the graph saver. Application data continues to use SQLite. The ordinary backend suite runs locally with no PostgreSQL service. The CI definition includes a separate PostgreSQL service job.
