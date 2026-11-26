# API contract

OpenAPI is served at `/docs` and `/openapi.json`. Application routes below use `/api/v1`. Read operations are available to the local browser. Mutations require the `X-Sentinel-Role` demo header and the listed role. Admin can perform investigator and approver actions.

| Method and path | Role | Contract |
| --- | --- | --- |
| GET /settings | Read | Local storage/provider configuration and cloud write state |
| GET /topology | Read | Service IDs and directed dependency pairs |
| GET /scenarios | Read | Catalog IDs and display names |
| POST /scenarios | Investigator | JSON `fault`; opens a new incident and records alert samples |
| GET /incidents | Read | Newest-first list with `before` timestamp and `limit` from 1 to 100 |
| GET /incidents/{id} | Read | Finding, observations, runbook references, resume availability, and ordered proposals |
| POST /incidents/{id}/investigate | Investigator | JSON `provider`, default simulator; returns 202 |
| POST /incidents/{id}/cancel | Investigator | Cancels running investigation |
| POST /incidents/{id}/resume | Investigator | Resume the failed attempt with its original provider and saved graph state |
| GET /incidents/{id}/events | Read | SSE with monotonic IDs and optional `Last-Event-ID` |
| POST /incidents/{id}/proposals | Investigator | Construct a revision-bound baseline restoration |
| POST /proposals/{id}/review | Approver | JSON `decision`, `digest`, and `reason` |
| POST /proposals/{id}/execute | Approver | Apply, verify, and return terminal execution state |
| GET /incidents/{id}/export | Read | Markdown postmortem download |
| GET /documents | Read | Document records without bodies |
| POST /documents | Investigator | JSON `title` and `body` |
| GET /documents/search?q=term | Read | Top matching chunk snippets with source lineage |
| DELETE /documents/{id} | Investigator | Delete document and remove its matches |
| GET /audit | Read | Latest 100 events, optionally filtered by `incident` |
| POST /benchmarks | Investigator | JSON integer `seed`; evaluate and store replay outcomes |
| GET /benchmarks | Read | Recent benchmark IDs and creation times |
| GET /benchmarks/{id} | Read | Seed, strategy summary, and per-case records |
| GET /benchmarks/{id}/export | Read | CSV per-case results |

Unversioned GET `/health` reports process health. GET `/ready` requires the local database and synthetic dependency.

Errors include a safe message and machine-readable code. The API emits an `X-Request-ID` response header. Writes above 128,000 bytes return 413. Invalid fields return 422. Role failures return 403. Missing records return 404. Stale state, duplicate content, or mismatched digest returns 409. Investigation concurrency saturation returns 429. Provider configuration or target availability can return 503.

### Seed over HTTP

```bash
curl -fsS -X POST http://127.0.0.1:8100/api/v1/scenarios \
  -H 'X-Sentinel-Role: investigator' \
  -H 'Content-Type: application/json' \
  -d '{"fault":"slow_query"}'
```

Use the returned ID for detail reads and subsequent operations. The action's HTTP response reports its recorded state. Treat `verified`, `rolled_back`, `stale`, and `uncertain` as distinct outcomes.
