# Google Cloud deployment design

**Status: not deployed.** This is a design note. The local application is runnable independently of GCP. Optional Vertex model access is covered in the README.

## Hosted successor architecture

| Concern | Proposed boundary |
| --- | --- |
| Frontend/API | Cloud Run behind authenticated ingress, with verified OIDC or IAP identity and audience |
| Worker | An authenticated task target with persistent job claims and a separate least-privilege identity |
| Storage | Cloud SQL PostgreSQL with versioned migrations, tenant-aware indexes, and row-level authorization tests. The optional PostgreSQL graph saver only stores investigation checkpoints |
| Retrieval | Verify pgvector availability for the selected PostgreSQL major release and instance configuration |
| Artifacts | Artifact Registry and a private bucket for synthetic benchmark exports |
| Credentials | Application Default Credentials through workload identity, with secrets supplied at runtime |
| Telemetry | Metadata-only OTLP collection and Cloud Logging/Monitoring integration |
| Changes | Synthetic controller runs in a separately scoped environment; cloud write permissions remain absent |

The hosted design requires implementing durable worker state and real authorization before sending traffic to Cloud Run. Pin the selected region, confirm service and model availability, run clean database migration and authorization tests, and inspect networking, alerting and spending estimates before provisioning. Deployments can create recurring Cloud SQL, network, build, and model costs.

## Cleanup planning

In a dedicated project, inventory and remove hosted services/jobs, task queues, database instances, export buckets, image repositories and associated secrets according to retention policy. Verify billing resources are gone. Account for retained backups and provider usage. This repository ships no billable infrastructure script.
