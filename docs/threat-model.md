# Threat model

The trust boundary is the local workstation and its trusted operator. The API and private checkout controller each run as a single process. The optional model provider receives the bounded synthetic checkout observation set. Never add real customer data, credentials, or production runbooks to this environment.

| Risk | Control | Residual exposure |
| --- | --- | --- |
| Browser cross-origin writes | Host and Origin checks, custom role header, same-origin bundle | A local caller can select any demo role or contact the private controller |
| Model instruction injection | Fixed read-only observation tool and output validation | Free-text summaries can still be wrong or misleading |
| Fabricated citations | Citation membership and abnormal matching-service checks | The validator cannot prove every natural-language statement |
| Unauthorized target selection | Fixed operation and target, typed controller command and configuration revision | Environment URLs are trusted administrator configuration |
| Approval replay or concurrent review | Exact digest, expiry and immediate transaction | Role identity is simulated |
| Ambiguous execution | Refuse repeated execution and record uncertain state after ambiguous failure | Manual reconciliation is required |
| Stored runbook instructions | Bounded runbook context is explicitly untrusted, model tools are read-only, and telemetry citations are checked | Model summaries may still reflect misleading content. Context snapshots persist in checkpoints and historical incidents |
| Resource pressure | 128 KB input cap, bounded document corpus, four active investigations | There is no shared-user rate limiting or public ingress hardening |
| Local audit tampering | Write ordinary events transactionally during transitions | A filesystem owner can modify the SQLite file |

A public deployment requires verified identity, tenant-scoped authorization on every data access, secret handling, a protected audit sink, and review of provider data flows. The current controller has zero cloud write integrations.
