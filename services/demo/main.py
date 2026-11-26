"""Synthetic checkout target. Bind this service to a private interface."""

import asyncio
import json
import logging
import secrets
import time
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

Fault = Literal[
    "healthy",
    "db_pool",
    "slow_query",
    "payment_timeout",
    "bad_config",
    "missing_secret",
    "expired_credential",
    "rate_limit",
    "memory_pressure",
    "dependency_dns",
    "queue_backlog",
]
FAULTS = {
    "db_pool": ("database", 503, "connection pool exhausted"),
    "slow_query": ("database", 200, "query exceeded latency objective"),
    "payment_timeout": ("payments", 504, "payment request reached deadline"),
    "bad_config": ("gateway", 503, "checkout route configuration invalid"),
    "missing_secret": ("payments", 503, "synthetic signing configuration unavailable"),
    "expired_credential": ("payments", 401, "synthetic credential expired"),
    "rate_limit": ("inventory", 429, "inventory request quota exhausted"),
    "memory_pressure": ("orders", 503, "simulated memory backpressure"),
    "dependency_dns": ("inventory", 502, "simulated dependency resolution failure"),
    "queue_backlog": ("notifications", 503, "notification queue over threshold"),
}
state = {"fault": "healthy", "revision": secrets.randbelow(2**40)}
logger = logging.getLogger("uvicorn.error")
app = FastAPI(title="Sentinel synthetic checkout target")


class Change(BaseModel):
    fault: Fault
    expected_revision: int | None = None


@app.get("/health")
def health():
    return {"status": "ready"}


@app.get("/control")
def control():
    return dict(state)


@app.put("/control")
async def update(change: Change):
    if (
        change.expected_revision is not None
        and change.expected_revision != state["revision"]
    ):
        raise HTTPException(409, "Demo revision changed")
    # No await between comparison and mutation, so this remains atomic on one event loop.
    state.update(fault=change.fault, revision=state["revision"] + 1)
    return dict(state)


@app.get("/components/{service}")
async def component(service: str):
    if service not in {
        "gateway",
        "orders",
        "payments",
        "inventory",
        "notifications",
        "database",
    }:
        raise HTTPException(404)
    started = time.perf_counter()
    fault = FAULTS.get(state["fault"])
    status, message = 200, "request completed"
    if fault and fault[0] == service:
        status, message = fault[1:]
        await asyncio.sleep(0.18 if state["fault"] == "slow_query" else 0.045)
    return {
        "service": service,
        "status": status,
        "message": message,
        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
    }


@app.get("/checkout")
async def checkout():
    import os

    revision = state["revision"]
    base = os.getenv("DEMO_SELF_URL", "http://127.0.0.1:8101")
    async with httpx.AsyncClient(base_url=base, timeout=2, trust_env=False) as client:
        results = []
        for wave in (
            ("gateway",),
            ("orders", "payments", "inventory"),
            ("database", "notifications"),
        ):
            responses = await asyncio.gather(
                *(client.get(f"/components/{s}") for s in wave)
            )
            results.extend(response.json() for response in responses)
    if revision != state["revision"]:
        raise HTTPException(409, "Synthetic configuration changed during checkout")
    trace = secrets.token_hex(12)
    logger.info(
        json.dumps(
            {
                "event": "checkout_probe",
                "trace": trace,
                "revision": revision,
                "statuses": {item["service"]: item["status"] for item in results},
            }
        )
    )
    return {"trace": trace, "revision": revision, "samples": results}
