"""Run a bounded fixture comparison through the investigation graph."""

import argparse
import asyncio
import json
import os
import tempfile
from pathlib import Path
from time import perf_counter

from packages.agent_runtime.core import gemini, simulate
from packages.agent_runtime.workflow import run_workflow

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "agent-evaluation.json"


async def evaluate(cases, providers):
    records = []
    for provider in providers:
        for case in cases:

            async def collect():
                return case["evidence"]

            async def retrieve(_evidence):
                return []

            async def diagnose(_provider, evidence, references):
                return (
                    await gemini(evidence, references)
                    if provider == "gemini"
                    else simulate(evidence)
                )

            started = perf_counter()
            predicted = None
            error = None
            try:
                state = await run_workflow(
                    f"eval:{provider}:{case['id']}",
                    provider,
                    collect,
                    retrieve,
                    diagnose,
                )
                predicted = state["finding"]["service"]
            except Exception as exc:
                error = type(exc).__name__
            records.append(
                {
                    "provider": provider,
                    "case": case["id"],
                    "expected": case["expected"],
                    "predicted": predicted,
                    "correct": predicted == case["expected"],
                    "duration_ms": round((perf_counter() - started) * 1000, 2),
                    "error": error,
                }
            )
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Opt in to billable Gemini inference"
    )
    args = parser.parse_args()
    if args.live and not os.environ.get("SENTINEL_MODEL"):
        parser.error(
            "--live requires SENTINEL_MODEL and configured provider credentials"
        )
    cases = json.loads(FIXTURE.read_text(encoding="utf-8"))
    providers = ["simulator", "gemini"] if args.live else ["simulator"]
    with tempfile.TemporaryDirectory(prefix="sentinel-eval-") as directory:
        os.environ["SENTINEL_DB"] = str(Path(directory) / "eval.sqlite3")
        os.environ.pop("SENTINEL_CHECKPOINT_POSTGRES_DSN", None)
        results = asyncio.run(evaluate(cases, providers))
    print(
        json.dumps(
            {
                "fixture": FIXTURE.name,
                "model": os.environ.get("SENTINEL_MODEL") if args.live else None,
                "results": results,
                "summary": {
                    provider: {
                        "correct": sum(
                            row["correct"]
                            for row in results
                            if row["provider"] == provider
                        ),
                        "total": len(cases),
                    }
                    for provider in providers
                },
            },
            indent=2,
        )
    )
    return int(any(row["error"] for row in results))


if __name__ == "__main__":
    raise SystemExit(main())
