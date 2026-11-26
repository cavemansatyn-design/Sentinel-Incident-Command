import asyncio
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient

from apps.api import main
from packages.agent_runtime.core import Finding, simulate, validate
from packages.evaluation.core import evaluate
from services.demo.main import FAULTS

INV = {"x-sentinel-role": "investigator"}
APP = {"x-sentinel-role": "approver"}
API = "/api/v1"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SENTINEL_DB", str(tmp_path / "test.sqlite3"))
    monkeypatch.setattr(main, "controller_lock", asyncio.Lock())
    state = {"fault": "healthy", "revision": 0}
    flags = {"fail_verification": False}

    async def controller(method, path, payload=None):
        if method == "PUT":
            if payload.get("expected_revision", state["revision"]) != state["revision"]:
                raise main.HTTPException(409)
            state.update(fault=payload["fault"], revision=state["revision"] + 1)
            return dict(state)
        if path == "/control":
            return dict(state)
        if path == "/checkout":
            fault = FAULTS.get(state["fault"])
            if flags["fail_verification"] and state["fault"] == "healthy":
                fault = FAULTS["db_pool"]
            samples = []
            for service in main.SERVICES:
                status, message = (
                    fault[1:] if fault and fault[0] == service else (200, "ok")
                )
                duration = (
                    180
                    if state["fault"] == "slow_query" and service == "database"
                    else 4
                )
                samples.append(
                    dict(
                        service=service,
                        status=status,
                        message=message,
                        duration_ms=duration,
                    )
                )
            return dict(samples=samples, trace="fixture", revision=state["revision"])
        raise AssertionError(path)

    monkeypatch.setattr(main, "demo", controller)
    with TestClient(main.app) as api:
        yield api, state, flags


def completed(api, fault="db_pool"):
    result = api.post(API + "/scenarios", headers=INV, json={"fault": fault})
    assert result.status_code == 201, result.text
    path = API + "/incidents/" + result.json()["id"]
    assert api.post(path + "/investigate", headers=INV, json={}).status_code == 202
    deadline = monotonic() + 2
    while monotonic() < deadline:
        data = api.get(path).json()
        if data["status"] == "completed":
            return path, data
        sleep(0.01)
    pytest.fail("Investigation did not complete")


def proposal(api, path):
    assert api.post(path + "/proposals", headers=INV).status_code == 201
    offer = api.get(path).json()["proposals"][0]
    return API + "/proposals/" + offer["id"], offer


def approval(offer, decision="approve"):
    return {
        "digest": offer["digest"],
        "decision": decision,
        "reason": "Verified evidence",
    }


def test_action_lifecycle(client):
    api, state, _ = client
    path, incident = completed(api)
    assert incident["finding"]["service"] == "database"
    action, offer = proposal(api, path)
    assert api.post(action + "/execute", headers=APP).status_code == 409
    assert (
        api.post(action + "/review", headers=INV, json=approval(offer)).status_code
        == 403
    )
    assert (
        api.post(
            action + "/review",
            headers=APP,
            json={**approval(offer), "digest": "0" * 64},
        ).status_code
        == 409
    )
    assert (
        api.post(
            action + "/review", headers=APP, json=approval(offer, "reject")
        ).json()["state"]
        == "rejected"
    )

    action, offer = proposal(api, path)
    with ThreadPoolExecutor(2) as pool:
        statuses = list(
            pool.map(
                lambda _: (
                    api.post(
                        action + "/review", headers=APP, json=approval(offer)
                    ).status_code
                ),
                range(2),
            )
        )
    assert sorted(statuses) == [200, 409]
    assert api.post(action + "/execute", headers=APP).json()["state"] == "verified"
    assert state["fault"] == "healthy"
    assert api.post(action + "/execute", headers=APP).status_code == 409
    assert "verification" in api.get(path + "/export").text


def test_rollback_and_stale_revision(client):
    api, state, flags = client
    path, _ = completed(api)
    action, offer = proposal(api, path)
    api.post(action + "/review", headers=APP, json=approval(offer))
    flags["fail_verification"] = True
    assert api.post(action + "/execute", headers=APP).json()["state"] == "rolled_back"
    assert state["fault"] == "db_pool"
    action, offer = proposal(api, path)
    api.post(action + "/review", headers=APP, json=approval(offer))
    assert api.post(action + "/execute", headers=APP).json()["state"] == "stale"


def test_healthy_control_and_origin(client):
    api, _, _ = client
    path, data = completed(api, "healthy")
    assert data["finding"]["service"] == "unknown"
    assert api.post(path + "/proposals", headers=INV).status_code == 409
    assert (
        api.post(
            API + "/scenarios",
            headers={**INV, "origin": "https://example.invalid"},
            json={"fault": "db_pool"},
        ).status_code
        == 403
    )
    assert (
        api.post(API + "/scenarios", headers=INV, json={"fault": "outside"}).status_code
        == 422
    )
    assert (
        api.post(API + "/scenarios", headers=INV, content="x" * 128001).status_code
        == 413
    )


def test_documents_and_benchmark(client):
    api, _, _ = client
    item = {
        "title": "Payments",
        "body": "Inspect the payment timeout when checkout fails.",
    }
    created = api.post(API + "/documents", headers=INV, json=item).json()
    assert api.post(API + "/documents", headers=INV, json=item).status_code == 409
    assert api.get(API + "/documents/search?q=payment").json()[0]["title"] == "Payments"
    assert (
        api.delete(API + "/documents/" + str(created["id"]), headers=INV).status_code
        == 204
    )
    assert api.get(API + "/documents/search?q=payment").json() == []
    result = api.post(API + "/benchmarks", headers=INV, json={"seed": 42}).json()
    assert len(result["cases"]) == 60
    assert result["tokens"] is None
    assert api.get(API + f"/benchmarks/{result['id']}/export").text.count("\n") == 61


def test_citations_and_multiple_signals():
    observations = [
        {
            "id": 1,
            "service": "database",
            "status": 503,
            "duration_ms": 4,
            "message": "pool",
        },
        {
            "id": 2,
            "service": "payments",
            "status": 504,
            "duration_ms": 4,
            "message": "deadline",
        },
    ]
    assert simulate(observations).service == "unknown"
    with pytest.raises(ValueError, match="outside"):
        validate(
            Finding(service="database", evidence_ids=[99], summary="pool"), observations
        )
    with pytest.raises(ValueError, match="lacks"):
        validate(
            Finding(service="inventory", evidence_ids=[1], summary="claim"),
            observations,
        )


def test_eval_seed():
    result = evaluate(42)
    assert [row["predicted"] for row in result["cases"]] == [
        row["predicted"] for row in evaluate(42)["cases"]
    ]
    assert result["summary"]["status_only"]["correct"] == 28
    assert result["summary"]["status_and_latency"]["correct"] == 30


def test_failed_investigation_can_resume_with_same_evidence(client, monkeypatch):
    api, _, _ = client
    search = main.search_runbooks
    attempts = 0

    def transient_search(*args):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise RuntimeError("Temporary retrieval failure")
        return search(*args)

    monkeypatch.setattr(main, "search_runbooks", transient_search)
    doc = {
        "title": "Pool guide",
        "body": "Check the database connection pool before resetting.",
    }
    assert api.post(API + "/documents", headers=INV, json=doc).status_code == 201
    identifier = api.post(
        API + "/scenarios", headers=INV, json={"fault": "db_pool"}
    ).json()["id"]
    path = API + "/incidents/" + identifier
    assert api.post(path + "/investigate", headers=INV, json={}).status_code == 202

    def wait_for(status):
        deadline = monotonic() + 5
        while monotonic() < deadline:
            result = api.get(path).json()
            if result["status"] == status:
                return result
            sleep(0.02)
        pytest.fail(f"Investigation did not become {status}")

    failed = wait_for("failed")
    assert failed["can_resume"] and len(failed["observations"]) == 12
    assert api.post(path + "/resume", headers=APP).status_code == 403
    assert api.post(path + "/resume", headers=INV).status_code == 202
    recovered = wait_for("completed")
    assert len(recovered["observations"]) == 12
    assert recovered["runbook_references"][0]["title"] == "Pool guide"
    assert any(
        row["kind"] == "investigation_resumed"
        for row in api.get(API + "/audit", params={"incident": identifier}).json()
    )
