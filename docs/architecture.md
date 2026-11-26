# Architecture and decision record

## ADR 001 · Run the complete workflow locally

**Decision.** Keep one API process, one synthetic checkout process, and one SQLite store. Serve built frontend assets from the API origin. Make the hosted-provider environment optional.

**Consequences.** The simulator starts without credentials or cloud infrastructure. SQLite writes serialize in short immediate transactions. A shared target and in-process queue limit this release to one trusted operator environment. The graph has its own SQLite checkpoint file or an optional PostgreSQL saver. App-wide PostgreSQL migrations, authenticated tenancy and durable leases are successor milestones.

## ADR 002 · Keep action authority outside investigation

The investigation adapter accepts an observation array and returns a typed finding. The simulator looks for one abnormal component. The ADK provider can read the same bounded data and return an explicit abstention. The validator requires all citations to belong to the active observation set and requires at least one abnormal sample for a named component. A finding can enable proposal creation. Only the proposal services construct and execute a fixed controller operation.

## ADR 003 · Revision-guard the synthetic side effect

The API serializes target mutations in one event loop. The private controller independently compares the expected revision before changing state. The revision starts at a random 40-bit value to reduce revision collisions after process restart. Approval and transition to executing are committed before the HTTP mutation. A crash between remote write and local outcome recording leaves an uncertain action. Reconcile against observations and controller state before opening a fresh incident.

## Persistence map

| Entity | Keys and lifecycle |
| --- | --- |
| Incident | Random ID, opening time, target revision and investigation status |
| Observation | Monotonic row ID, incident foreign key, phase, timestamp, measured duration and correlation ID |
| Proposal | Random ID, incident foreign key, immutable JSON, digest, expiry and mutable state |
| Event | Monotonic row ID, optional incident foreign key, actor role and JSON detail |
| Document | Row ID, unique content checksum, title, text and timestamp |
| Benchmark | Row ID, creation time and bounded result payload |

The schema initializes on startup. SQLite WAL and foreign keys are enabled. Detail reads materialize all observations for one incident and list endpoints are bounded. Local history persists until the operator removes the database. The maintenance runbook documents offline backup and reset.

## Events and restarts

SSE pulls events by numeric ID and returns a heartbeat when the cursor is caught up. Streams reconnect after a bounded interval. The browser refreshes incident detail on events and also polls it periodically. Audit is queryable independently of stream connectivity. Live Gemini session state is ephemeral. LangGraph steps write synchronous checkpoints under a versioned investigation attempt ID. Resume reloads the state and runs the pending step. MCP exposes read-only localhost context over stdio. An application restart preserves committed observations and outcomes, marks interrupted investigations failed, and marks interrupted execution uncertain.
