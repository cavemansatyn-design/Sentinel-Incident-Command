import asyncio
import os
from uuid import uuid4

import pytest

from packages.agent_runtime.core import simulate
from packages.agent_runtime.workflow import run_workflow
from packages.retrieval.core import search


CHECKPOINT_BACKENDS = ["sqlite"] + (
    ["postgres"] if os.getenv("SENTINEL_TEST_POSTGRES_DSN") else []
)


@pytest.mark.parametrize("backend", CHECKPOINT_BACKENDS)
def test_workflow_resumes_after_failure_without_repeating_completed_nodes(
    tmp_path, monkeypatch, backend
):
    monkeypatch.setenv("SENTINEL_DB", str(tmp_path / "sentinel.sqlite3"))
    monkeypatch.delenv("SENTINEL_CHECKPOINT_POSTGRES_DSN", raising=False)
    if backend == "postgres":
        monkeypatch.setenv(
            "SENTINEL_CHECKPOINT_POSTGRES_DSN", os.environ["SENTINEL_TEST_POSTGRES_DSN"]
        )
    attempt = uuid4().hex
    calls = {"collect": 0, "retrieve": 0, "diagnose": 0}

    async def collect():
        calls["collect"] += 1
        return [
            {
                "id": 9,
                "service": "payments",
                "status": 504,
                "duration_ms": 80,
                "message": "Timeout",
            }
        ]

    async def retrieve(evidence):
        calls["retrieve"] += 1
        assert evidence[0]["id"] == 9
        return [{"id": "1:0", "text": "Check payments timeout"}]

    async def diagnose(provider, evidence, references):
        calls["diagnose"] += 1
        assert provider == "simulator" and references[0]["id"] == "1:0"
        if calls["diagnose"] == 1:
            raise RuntimeError("interrupted")
        return simulate(evidence)

    with pytest.raises(RuntimeError, match="interrupted"):
        asyncio.run(run_workflow(attempt, "simulator", collect, retrieve, diagnose))

    for _ in range(2):
        result = asyncio.run(
            run_workflow(attempt, "simulator", collect, retrieve, diagnose, resume=True)
        )
        assert result["finding"]["evidence_ids"] == [9]
    assert calls == {"collect": 1, "retrieve": 1, "diagnose": 2}


def test_healthy_branch_skips_retrieval_and_model(tmp_path, monkeypatch):
    monkeypatch.setenv("SENTINEL_DB", str(tmp_path / "sentinel.sqlite3"))
    monkeypatch.delenv("SENTINEL_CHECKPOINT_POSTGRES_DSN", raising=False)

    async def collect():
        return [{"id": 1, "service": "payments", "status": 200, "duration_ms": 10}]

    async def unreachable(*args):
        pytest.fail("Healthy observations should bypass retrieval and diagnosis")

    state = asyncio.run(
        run_workflow("healthy", "gemini", collect, unreachable, unreachable)
    )
    assert state["finding"]["service"] == "unknown"


def test_langchain_retrieval_preserves_provenance_and_ignores_nonmatches():
    chunk = {
        "id": "3:0",
        "title": "Runbook",
        "text": "Délai payments",
        "offset": 0,
        "checksum": "digest",
    }
    assert search("DÉLAI", [chunk])[0]["checksum"] == "digest"
    assert search("inventory", [chunk]) == []
