# Sentinel

**An incident investigation console for a synthetic checkout system.** Follow a checkout alert to its component-level observations, validate a diagnosis against evidence, review an exact remediation, and verify the result with another checkout probe.

Sentinel runs locally with no credentials. The default investigator is a deterministic simulator. The optional Gemini investigator uses Google's Agent Development Kit (ADK) with a read-only observation tool. LangGraph orchestrates both paths. LangChain retrieves runbook context, and both investigators use the same evidence validator and the same application-owned remediation workflow.

> **Local portfolio release.** The checkout system, role switch, and faults are synthetic. Operate the demo on loopback. See [implementation status](docs/implementation-status.md) for delivered and deferred scope and [verification](docs/verification.md) for executed checks.

## Contents

- [Quickstart](#quickstart)
- [Three-minute demo](#three-minute-demo)
- [Console views](#console-views)
- [Architecture](#architecture)
- [Fault catalog](#fault-catalog)
- [Investigation providers](#investigation-providers)
- [Evidence and retrieval](#evidence-and-retrieval)
- [Remediation and durability](#remediation-and-durability)
- [Observability and evaluation](#observability-and-evaluation)
- [Verification and development](#verification-and-development)
- [Troubleshooting](#troubleshooting)
- [Deployment and roadmap](#deployment-and-roadmap)

## Quickstart

Use Python **3.12** and Node **22 LTS** or newer. Run commands from the extracted repository root. The initial installation uses package registries. The simulator requires no network access outside loopback once installed.

### Native installation

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm --prefix apps/web ci
npm --prefix apps/web run build
.venv/bin/python scripts/serve.py
```

PowerShell uses the same repository and build.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix apps/web ci
npm.cmd --prefix apps/web run build
.\.venv\Scripts\python.exe scripts/serve.py
```

Open [the console](http://127.0.0.1:8100/), [the API reference](http://127.0.0.1:8100/docs), or [readiness](http://127.0.0.1:8100/ready). The launcher manages the console API on port 8100 and the private synthetic checkout service on port 8101. Stop both with Ctrl+C.

### Docker Compose

Requires Docker Engine or Desktop and a Compose release supporting `up --wait`. The Compose definition is provided and its container boot remains unverified in the authoring environment.

```bash
docker compose up --build -d --wait
docker compose logs -f console checkout
docker compose down
```

The console binds to `127.0.0.1:8100`. The checkout container has no published port. A named volume holds the SQLite application database and LangGraph checkpoints. `docker compose down --volumes` permanently deletes that state.

### Initialize a healthy control

The console starts with an empty incident queue. Launch **Healthy** in the UI to record a clean trace, or run `make seed` with the service already running. Every launch creates a new incident and replaces the single live fixture revision.

## Three-minute demo

1. **00:00 · Produce a fault.** With the demo role set to **investigator**, choose **Payment Timeout** and launch it. The dependency graph marks payments degraded. Open Telemetry and inspect the checkout observation, modeled status, measured execution duration, and correlation ID.
2. **00:40 · Establish evidence.** Optionally add a Runbooks entry titled **Payments timeouts** with the body **Check the payments request deadline and downstream health before restoring baseline.** Return to Overview and choose **Start investigation** with **Offline simulator** selected. The timeline records collection and validation. Open **Inspect evidence** to filter to the cited component and investigation phase.
3. **01:20 · Review an exact change.** Create a proposal. Inspect the target revision, expiry, risk, rollback text, and SHA-256 digest. Switch the demo role to **approver**, supply a reason, and approve the proposal. You can also reject it, switch back to investigator, and create a fresh proposal.
4. **02:00 · Verify recovery.** Execute the approved change and confirm the dialog. The synthetic target resets to baseline and a fresh checkout probe verifies the six components. Download the Markdown postmortem.
5. **02:40 · Compare strategies.** Switch to investigator and open **Evaluation**. Run seed 42, inspect the per-case results, and download the CSV.

For a second pass, choose **Slow Query** to see an abnormal latency signal with a modeled HTTP 200 status. Choose **Healthy** to see an indeterminate diagnosis and an unavailable remediation action.

## Console views

| View | What you can do |
| --- | --- |
| Overview | Launch a scenario, select an incident, inspect the dependency graph and latest latency samples, investigate, review a proposal, and download a postmortem |
| Telemetry | Filter checkout observations by incident, service, and phase, and inspect correlation IDs |
| Runbooks | Store synthetic Markdown or plain text, search matching chunks, inspect checksums and offsets, and delete documents |
| Evaluation | Run a deterministic benchmark, reopen past results, inspect individual predictions and confusion matrices, and download CSV |
| Audit | Review recent operator and worker events and filter by actor or event |

The console uses a warm off-white palette, square borders, cobalt actions, and text labels for service and action states. Graph nodes have a matching row of keyboard-operable buttons. Tables scroll inside their containers on narrow screens.

## Architecture

```mermaid
flowchart TD
    UI["React browser console"] --> API["FastAPI API"]
    API --> SQL["SQLite state and events"]
    API --> Demo["Synthetic checkout controller"]
    Demo --> Probes["Six HTTP component probes"]
    API --> Runtime["LangGraph investigation"]
    Runtime --> Checkpoints["SQLite or PostgreSQL checkpoints"]
    Runtime --> Context["LangChain runbook retrieval"]
    Runtime --> Validate["Evidence validator"]
    Validate --> API
```

| Layer | Technology | Responsibility |
| --- | --- | --- |
| UI | React 19, TypeScript, Vite, CSS and SVG | Render the command center and call the versioned API |
| API | FastAPI, Pydantic, HTTPX and Uvicorn | Validate requests, authorize demo roles, collect evidence, and coordinate actions |
| State | SQLite in WAL mode | Store incidents, observations, proposal state, events, documents, and benchmark results |
| Checkout | Private FastAPI process | Serve synthetic HTTP probes and compare-and-set fixture revisions |
| Investigation | LangGraph, deterministic Python rules, Google ADK and Google Gen AI SDK | Orchestrate a checkpointed diagnosis or abstention |
| Retrieval | LangChain Core documents, embeddings interface and vector store | Locate runbook context for a checkout investigation |
| Integration | MCP Python SDK over stdio | Expose read-only local incident context and runbook search |
| Observability | Event records and OpenTelemetry spans | Explain investigation and action progress without capturing model prompts |
| Verification | Pytest, Ruff, TypeScript, Playwright configuration, and GitHub Actions | Exercise API boundaries, runtime contracts, builds, and browser workflows |

The checkout controller makes actual HTTP requests in three waves. Its components share one synthetic process. Each component response carries modeled downstream status and measured handler duration. A status shown in the UI is the modeled component result carried in the probe response.

```mermaid
sequenceDiagram
    participant O as Operator
    participant A as API
    participant D as Demo controller
    participant I as Investigator
    O->>A: Launch and investigate
    A->>D: Sample checkout
    D-->>A: Revision and correlated observations
    A->>I: Investigate bounded evidence
    I-->>A: Finding with observation IDs
    O->>A: Approve exact proposal digest
    O->>A: Confirm execution
    A->>D: Restore baseline at expected revision
    A->>D: Verify with another checkout probe
    A-->>O: Record verified, stale, rolled back, or uncertain
```

The [architecture notes](docs/architecture.md) describe transaction boundaries, storage, and reopen behavior. [API contracts](docs/api.md) list endpoints and roles.

## Fault catalog

| Scenario | Modeled component | Signal |
| --- | --- | --- |
| Healthy | All six | Status 200 and normal handler latency |
| DB Pool | Database | 503 with connection pool exhaustion |
| Slow Query | Database | 200 with simulated delay above the 120 ms threshold |
| Payment Timeout | Payments | 504 with a deadline observation |
| Bad Config | Gateway | 503 with invalid checkout configuration |
| Missing Secret | Payments | 503 with a synthetic signing configuration issue |
| Expired Credential | Payments | 401 with synthetic credential expiry |
| Rate Limit | Inventory | 429 with modeled quota exhaustion |
| Memory Pressure | Orders | 503 with simulated backpressure |
| Dependency DNS | Inventory | 502 with a synthetic resolution failure |
| Queue Backlog | Notifications | 503 with a simulated queue threshold breach |

Fault activation is in-memory and a checkout restart starts healthy with a new revision. DNS, credentials, queues, database pools, and memory pressure are represented by bounded fixture behavior. No external system is modified.

## Investigation providers

### Simulator

The simulator classifies a sample as abnormal when its modeled status is at least 400 or its duration is at least 120 ms. One abnormal component yields a finding with a numeric evidence ID. Multiple abnormal components and healthy observations yield `unknown`. There are no simulated tokens or costs.

### Gemini with Google ADK

The optional environment pins the ADK and Google Gen AI SDK versions. Install it in a separate environment.

```bash
python3.12 -m venv .venv-adk
.venv-adk/bin/python -m pip install -r requirements-adk.txt
export SENTINEL_MODEL='<Gemini model available in your project>'
export GOOGLE_GENAI_USE_VERTEXAI=TRUE
export GOOGLE_CLOUD_PROJECT='<your-project>'
export GOOGLE_CLOUD_LOCATION='<your-region-or-global>'
gcloud auth application-default login
.venv-adk/bin/python scripts/serve.py
```

For the Gemini Developer API, set `GOOGLE_GENAI_USE_VERTEXAI=FALSE` and set `GOOGLE_API_KEY` using your normal secret handling workflow. For PowerShell use `$env:VARIABLE = 'value'` and `.\.venv-adk\Scripts\python.exe`. See [Google ADK documentation](https://google.github.io/adk-docs/) for provider setup and model access.

Choose **Gemini / ADK** in the investigation panel. The implementation runs an ADK `LlmAgent` via `InMemoryRunner` and a per-investigation session. Its only tool exposes the bounded observation snapshot and up to three untrusted runbook passages. ADK has a three-model-call ceiling, at most two successful tool reads, generation limit of 700 output tokens per call, and a 30-second application timeout. The app validates the result with Pydantic and checks that each cited ID belongs to the investigation. A named component requires a matching abnormal observation. ADK sessions are ephemeral. LangGraph checkpoints, application results, and events persist independently. The real runner and tool dispatch passed the credential-free contract with a stub model. Authenticated inference was untested.

## Evidence and retrieval

- Each probe persists the service, status, duration, phase, UTC ingestion timestamp, and checkout correlation ID.
- Finding text is a diagnosis candidate. The independent evidence validator checks the citation IDs and abnormal-service predicate. The Telemetry view shows the underlying observation.
- Runbooks use SHA-256 content deduplication and fixed character chunks of 850 with 150 characters of overlap. LangChain Core ranks overlapping passages by cosine similarity on deterministic, signed token-hash vectors. This is local lexical retrieval with no embedding API or semantic model. Results include the source title, checksum, offset, snippet, and score.
- The runbook store accepts 100 synthetic documents at up to 16,000 characters each. Documents are immediately searchable or removable. Both investigation modes retrieve context, and Gemini can read it through the observation tool. Runbook references include the source checksum and offset. Numeric evidence citations refer to telemetry. Past incident snapshots retain their retrieved context after a source is deleted.

## Remediation and durability

The application permits one operation, `restore_demo_baseline`, against the fixed `synthetic-checkout` target. The immutable payload includes the expected revision, evidence, desired state, risk, expiry, and rollback description. The review API verifies the digest of that payload before recording an approval. The execute API requires the approver role, rechecks the digest and expiry, and acquires the single-controller lock.

The controller compares the fixture revision before applying the change. If verification fails after a known successful write, the API attempts to restore the prior fixture at the revision it just set. If the write result is ambiguous, the proposal becomes `uncertain` and waits for operator reconciliation. Retrying that proposal cannot repeat the action.

An investigation can move from open, failed, or cancelled to running, then complete or fail. The API runs investigation work in process and exposes persisted SSE events with `Last-Event-ID` replay and a polling fallback. A restart marks running work failed and executing proposals uncertain. For a failed attempt choose **Resume from checkpoint** to preserve the attempt, or **Start new attempt** to sample again. A resumed attempt reuses saved evidence and context if those stages completed. If the controller changed in the meantime, the proposal’s separate revision check still prevents stale execution. Run one API process and one checkout process per local environment.

The demo role header is selectable by design. See [security](SECURITY.md) and the [threat model](docs/threat-model.md) for the trust boundary.

### LangGraph checkpoints

The graph collects evidence, branches to abstention on healthy telemetry, retrieves runbooks for abnormal samples, runs the selected investigator, and validates the finding. It checkpoints at step boundaries. A node interrupted before its checkpoint can run again, including a repeated model call. Remediation remains outside the graph.

Local checkpoints use `<SENTINEL_DB>.graph.sqlite3`. To use the optional PostgreSQL saver, set `SENTINEL_CHECKPOINT_POSTGRES_DSN` to a dedicated database connection string. Its first use initializes checkpoint tables, so the database identity requires the corresponding schema permissions. The app still stores incidents and audit records in SQLite. Keep using the same checkpoint backend for an attempt you plan to resume. The same recovery contract passed against a local PostgreSQL 16.2 instance.

### Read-only MCP

Start the API first. Configure an MCP host to run `python -m apps.mcp_server` from the repository root using the Sentinel virtual environment. Set `SENTINEL_API_PORT` in the subprocess environment if using a nondefault port. The official SDK provides two stdio tools: `incident_context` for a finding and its cited telemetry, and `search_runbooks` for matching synthetic passages. The bridge calls the loopback API and exposes no write tools.

## Observability and evaluation

Set `SENTINEL_TRACE_EXPORT=console` before running the launcher to emit local OpenTelemetry spans. The app records the investigation scope, checkout probes, and ADK synthesis, without recording request payloads or model prompts in those spans. Checkout correlation IDs connect the component observations in a sample. The incident timeline shows application audit events, independent of the optional exporter.

The evaluation harness generates 30 replay cases from the 10 fixture families, with two signal-bearing variants and an evidence-missing variant per family. Both strategies see the same observations. Scoring happens after prediction. Seed 42 produced the following results in the local checks.

| Strategy | Correct | Total |
| --- | ---: | ---: |
| Status only | 28 | 30 |
| Status and latency | 30 | 30 |

The difference comes from two slow-query cases with a 200 result. This fixture intentionally exercises the latency rule. It provides no estimate of generalization or Gemini model quality. Duration percentiles measure in-process per-case rule execution and vary by machine. Model cost and token usage are unavailable in simulator runs. [Evaluation methodology](docs/evaluation.md) covers denominators, timing, and reproducibility.

## Verification and development

| Command | Purpose |
| --- | --- |
| `make setup` | Create a venv, install the pinned packages, install frontend dependencies, and build |
| `make test` | Run isolated state tests, a real HTTP integration flow, and UI component checks |
| `make lint` | Run Ruff, Prettier verification, and the TypeScript/Vite build |
| `make benchmark` | Print local seed-42 fixture summaries |
| `make e2e` | Build the UI and run the Playwright workflows against a temporary database |

Install a Playwright browser before `make e2e` using `cd apps/web && npx playwright install chromium`. Set `CHROMIUM_PATH` to select an existing compatible executable. GitHub Actions runs offline checks and a separate ADK contract job. See [verification.md](docs/verification.md) for executed commands, environment limitations, and exit status.

```text
sentinel/
├── apps/api/                 API, persistence, and demo action orchestration
├── apps/mcp_server.py        Read-only stdio connector
├── apps/web/                 Console, locked frontend dependencies, browser tests
├── packages/agent_runtime/   LangGraph, simulator, ADK, and evidence validation
├── packages/evaluation/      Seeded offline strategy comparison
├── packages/retrieval/       Runbook ranking
├── packages/telemetry/       OpenTelemetry configuration
├── services/demo/           Synthetic checkout and revisioned fault controller
├── scripts/                 Loopback launcher and provider comparison
├── tests/                   API, real HTTP, and ADK contract checks
├── docs/                    Design notes, runbook, verification, and roadmap
├── .github/workflows/       Verification workflow
├── Dockerfile
├── compose.yaml
└── Makefile
```

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Home page returns 404 | Run `npm --prefix apps/web run build`, then restart the API so it mounts the built assets |
| Readiness returns 503 | Check that the checkout process starts on 8101 or inspect `docker compose logs checkout` |
| Proposal becomes stale | A different scenario was launched or the checkout target restarted. Launch a new incident for the current revision |
| Gemini option is unavailable | Install the ADK environment and set `SENTINEL_MODEL` before starting the API |
| Investigation fails in Gemini mode | Verify credentials, project, location, model access, quotas, and outbound connectivity. The event history reports a sanitized error class |
| UI says polling or reconnecting | The event stream reconnects periodically. The console also refreshes incident state via REST |
| Benchmark accuracy differs from an earlier run | Compare seed, fixture version, strategy, and local source revision. Timings naturally differ |
| Local ports are already occupied | Stop the processes or set `SENTINEL_API_PORT` and `SENTINEL_DEMO_PORT`. The bundled browser checks use the default ports |

## Deployment and roadmap

**Cloud deployment status: not deployed.** Vertex AI authentication and ADK execution are separate from hosting the console. The current runtime is a loopback demo with a user-selectable role header and a shared single-worker target. The [GCP deployment design](docs/gcp-deployment.md) describes the identity, workload, and persistence requirements for a hosted successor.

The next milestones are authenticated tenant scoping, a durable distributed job queue, production data migrations, specialist agent orchestration, retrieval-quality validation, OTLP export, and a real operator pilot. Consult the [implementation status](docs/implementation-status.md) for the feature-by-feature scope.

### Portfolio description

> Built a local incident investigation console with React and FastAPI, a synthetic checkout environment with ten injectable fault types, and a revision-bound remediation workflow with audit events and recovery verification.

> Built a checkpointed LangGraph investigation with LangChain Core runbook retrieval, Google ADK diagnosis, and a read-only MCP bridge. Tested resume without repeating completed evidence collection.

Run `python -m scripts.evaluate_agent` in the project environment for a four-case graph comparison fixture. `--live` additionally tests Gemini with configured credentials and can incur charges. See [evaluation](docs/evaluation.md).

See the [interview notes](docs/interview.md) and [hypothetical discovery template](docs/discovery-template.md) for presentation and research material.

## Publish to GitHub

Create an empty repository, then run these commands from the extracted `sentinel` directory. Replace the remote with your repository URL.

```bash
git init -b main
git add .
git diff --cached --stat
git commit -m "Initial Sentinel release"
git remote add origin https://github.com/YOUR_USERNAME/sentinel.git
git push -u origin main
```

Environment files, SQLite databases, installed dependencies, and compiled assets are excluded by `.gitignore`. The workflow installs and builds from the committed source and lockfiles.

## License

[MIT](LICENSE)
