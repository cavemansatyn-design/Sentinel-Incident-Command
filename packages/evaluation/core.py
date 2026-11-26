"""Offline replay evaluation. Labels are never passed to the diagnosis functions."""

import random
import statistics
import time

from packages.agent_runtime.core import abnormal, simulate
from services.demo.main import FAULTS


def evaluate(seed):
    rng = random.Random(seed)
    cases = []
    for variant in range(3):
        for family, (service, status, message) in FAULTS.items():
            evidence = [
                {
                    "id": 1,
                    "service": "gateway",
                    "status": 200,
                    "duration_ms": 2,
                    "message": "baseline",
                }
            ]
            expected = service if variant != 2 else "unknown"
            if variant != 2:
                evidence.append(
                    {
                        "id": 2,
                        "service": service,
                        "status": status,
                        "duration_ms": 170 if status == 200 else rng.uniform(20, 90),
                        "message": message,
                    }
                )
            rng.shuffle(evidence)
            for strategy in ("status_only", "status_and_latency"):
                started = time.perf_counter()
                if strategy == "status_only":
                    predicted = next(
                        (item["service"] for item in evidence if item["status"] >= 400),
                        "unknown",
                    )
                else:
                    predicted = simulate(evidence).service
                cases.append(
                    {
                        "case": f"{family}-{variant}",
                        "expected": expected,
                        "predicted": predicted,
                        "correct": expected == predicted,
                        "abnormal_samples": sum(abnormal(item) for item in evidence),
                        "strategy": strategy,
                        "duration_ms": (time.perf_counter() - started) * 1000,
                    }
                )
    summary = {}
    for strategy in ("status_only", "status_and_latency"):
        group = [case for case in cases if case["strategy"] == strategy]
        summary[strategy] = {
            "correct": sum(case["correct"] for case in group),
            "total": len(group),
            "p50_ms": statistics.median(case["duration_ms"] for case in group),
            "p95_ms": statistics.quantiles(
                [case["duration_ms"] for case in group], n=20, method="inclusive"
            )[18],
        }
    return {
        "provider": "simulator",
        "fixture_version": 1,
        "seed": seed,
        "cases": cases,
        "summary": summary,
        "tokens": None,
        "estimated_cost": None,
    }
