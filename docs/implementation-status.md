# Implementation status

| Brief area | Status | Delivered scope or remaining work |
| --- | --- | --- |
| Local incident-to-recovery workflow | Implemented and tested | Real HTTP checkout probes, investigation, evidence, review, verification, audit and export |
| Fault catalog | Implemented and tested | Ten injectable fault families, healthy control, 30 seeded replay cases |
| Real ADK runtime | Implemented and contract-tested | Single read-only synthesizer, structured result and evidence validation; authenticated Gemini call not run |
| Specialist orchestration | Deferred | Supervisor, parallel specialists, reflection and context compression |
| Data and SQL migrations | Partial | Local SQLite schema and transactional state; PostgreSQL/pgvector, Alembic, tenancy and generalized ingestion deferred |
| Retrieval | Implemented and tested at local scope | LangChain Core vector search with local token-hash embeddings, source lineage and investigator integration. Remote embeddings and retrieval-quality benchmark deferred |
| State and concurrency | Partial | Checkpointed LangGraph continuation, SSE and cancellation tested locally. Postgres saver passed a real PostgreSQL 16.2 contract; distributed leases deferred |
| Security | Local controls tested | Role demonstration and revision/digest enforcement; OIDC, identity separation and tenant authorization deferred |
| Remediation | Implemented and tested | One fixed demo reset action, independent verification, rollback on known failed verification |
| Console | Implemented and build-tested | Overview, telemetry, runbooks, evaluation, audit; standalone studio, time scrubber and advanced charts deferred |
| Observability | Partial | Audit and optional console spans; OTLP collector, cloud exporter, token/cost reporting deferred |
| Evaluation | Implemented and tested at fixture scope | Two deterministic strategies with CSV/JSON and a separate opt-in Gemini comparison harness. Authenticated inference and multi-agent ablations unrun |
| Browser verification | Blocked in authoring environment | Playwright workflows included; Chromium launch denied required socket operation |
| Containers | Implemented, boot not tested | Compose and multi-stage image supplied; Docker CLI unavailable |
| MCP | Implemented and tested | Read-only stdio tool discovery and incident context against the live local API |
| Cloud | Design only | No infrastructure provisioned or cloud authentication attempted |
