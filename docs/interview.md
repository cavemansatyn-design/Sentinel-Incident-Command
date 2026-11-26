# Portfolio walkthrough

Start with the three-minute demo in the README. During discussion, explain the following engineering decisions.

- **Action authority.** The investigator only produces a finding. The application creates a deterministic proposal and checks revision, digest and expiry before allowing a restricted write.
- **Crash window.** A controller request can reach the target even if the API misses the response. The uncertain state prevents blind retry.
- **Reproducibility.** The project uses a deterministic offline investigator and an independent credential-free contract test of the real ADK runner. Those checks answer different questions.
- **Model grounding.** An observation ID must exist and support the named service, while natural-language judgment stays visible for human review.
- **Evaluation.** The fixture benchmark exposes the exact two slow-query misses in the status-only strategy. A real study would use held-out incident sources and an explicit budget.
- **Storage.** SQLite and one worker keep the local demonstration small. Multi-tenancy and durable scheduling require different operational and identity assumptions.
