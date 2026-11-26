# Evaluation

## Reproduce

```bash
make benchmark
```

To persist per-case results, open Evaluation in the console and run seed 42. The UI displays fixture strategy accuracy as a count and denominator, elapsed rule durations, and the full expected versus predicted table. Download the case CSV. The detail endpoint provides JSON.

## Protocol

Fixture version 1 enumerates the ten demo families. Each family contributes two cases with the corresponding component signal and one with that signal absent. Observations are shuffled by the seed, and modeled durations vary for errors. Case IDs and expected outputs are maintained by the evaluator and are passed to scoring after each prediction.

| Metric | Definition |
| --- | --- |
| Correct component | Predicted service equals the expected service |
| Correct abstention | Predicted service is unknown where the signal is absent |
| Aggregate accuracy | Correct component and abstention results divided by all cases |
| p50 latency | Median elapsed duration measured around one rule invocation |
| p95 latency | Inclusive 95th percentile of per-case rule invocation durations |
| Cost and tokens | Null for simulator runs |

Seed 42 returned 28/30 for status-only and 30/30 for status plus latency. Both correctly abstain for the ten missing-signal examples. Both receive the same observation sets. There are no repeated stochastic model trials or held-out validation claims. These examples are generated alongside the implementation and mainly serve as deterministic acceptance coverage. Model quality, retrieval recall, cost, and cross-incident generalization require separately labeled datasets and runs.

## Agent graph fixture

Use the project environment to run `python -m scripts.evaluate_agent`. This exercises the actual checkpointed graph against four versioned fixtures: throttling, high latency, competing signals, and healthy telemetry. The report includes expected and predicted service, end-to-end elapsed time, and error class. Schema and telemetry citations are validated before any prediction is counted.

With the optional ADK environment and configured credentials, add `--live` to compare the simulator and Gemini on the same cases. Gemini calls can incur charges. The healthy control bypasses model calls. A model or validation error is included in the denominator and produces a nonzero exit. This deliberately small fixture is useful for regression checks and cannot estimate generalization. The harness does not estimate token cost.
