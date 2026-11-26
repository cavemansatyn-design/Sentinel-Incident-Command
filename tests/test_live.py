"""Exercise the real ASGI servers on private HTTP sockets."""

import asyncio
import os
import socket
import subprocess
import sys
from time import monotonic, sleep

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from services.demo.main import FAULTS


async def mcp_contract(port, incident):
    parameters = StdioServerParameters(
        command=sys.executable,
        args=["-m", "apps.mcp_server"],
        env={"SENTINEL_API_PORT": str(port)},
    )
    async with stdio_client(parameters) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            manifest = await session.list_tools()
            assert {tool.name for tool in manifest.tools} == {
                "incident_context",
                "search_runbooks",
            }
            result = await session.call_tool(
                "incident_context", {"incident_id": incident}
            )
            assert not result.isError
            assert result.structuredContent["finding"]["service"] == "notifications"
            assert len(result.structuredContent["evidence"]) == 1


def test_real_http_checkout_and_event_replay(tmp_path):
    with socket.socket() as first, socket.socket() as second:
        first.bind(("127.0.0.1", 0))
        second.bind(("127.0.0.1", 0))
        api_port = first.getsockname()[1]
        demo_port = second.getsockname()[1]
    env = {
        **os.environ,
        "SENTINEL_API_PORT": str(api_port),
        "SENTINEL_DEMO_PORT": str(demo_port),
        "SENTINEL_DB": str(tmp_path / "network.sqlite3"),
    }
    with (tmp_path / "server.log").open("w+") as output:
        launcher = subprocess.Popen(
            [sys.executable, "scripts/serve.py"],
            env=env,
            stdout=output,
            stderr=subprocess.STDOUT,
        )
        try:
            with httpx.Client(
                base_url=f"http://127.0.0.1:{api_port}", timeout=5, trust_env=False
            ) as client:
                deadline = monotonic() + 8
                while True:
                    try:
                        if client.get("/ready").is_success:
                            break
                    except httpx.TransportError:
                        pass
                    if monotonic() >= deadline or launcher.poll() is not None:
                        output.seek(0)
                        raise AssertionError("Servers did not start\n" + output.read())
                    sleep(0.05)
                api = "/api/v1"
                inv = {"x-sentinel-role": "investigator"}
                app = {"x-sentinel-role": "approver"}
                for name, (service, status, _) in FAULTS.items():
                    response = client.post(
                        api + "/scenarios", headers=inv, json={"fault": name}
                    )
                    assert response.status_code == 201
                    path = api + "/incidents/" + response.json()["id"]
                    evidence = client.get(path).json()["observations"]
                    assert (
                        len(evidence) == 6
                        and len({item["trace"] for item in evidence}) == 1
                    )
                    affected = next(
                        item for item in evidence if item["service"] == service
                    )
                    assert affected["status"] == status
                    if name == "slow_query":
                        assert affected["duration_ms"] >= 120

                assert (
                    client.post(path + "/investigate", headers=inv, json={}).status_code
                    == 202
                )
                deadline = monotonic() + 5
                while monotonic() < deadline:
                    incident = client.get(path).json()
                    if incident["status"] == "completed":
                        break
                    sleep(0.05)
                assert incident["status"] == "completed"
                assert incident["finding"]["service"] == "notifications"
                with client.stream("GET", path + "/events") as stream:
                    first_event = int(next(stream.iter_lines()).split(": ")[1])
                with client.stream(
                    "GET", path + "/events", headers={"Last-Event-ID": str(first_event)}
                ) as stream:
                    assert int(next(stream.iter_lines()).split(": ")[1]) > first_event

                assert client.post(path + "/proposals", headers=inv).status_code == 201
                offer = client.get(path).json()["proposals"][0]
                proposal = api + "/proposals/" + offer["id"]
                assert (
                    client.post(
                        proposal + "/review",
                        headers=app,
                        json={
                            "digest": offer["digest"],
                            "decision": "approve",
                            "reason": "Live smoke test",
                        },
                    ).status_code
                    == 200
                )
                assert (
                    client.post(proposal + "/execute", headers=app).json()["state"]
                    == "verified"
                )
                evidence = client.get(path).json()["observations"]
                assert all(
                    item["status"] == 200
                    for item in evidence
                    if item["phase"] == "verification"
                )
                assert client.get(path + "/export").status_code == 200
                asyncio.run(mcp_contract(api_port, incident["id"]))
        finally:
            launcher.terminate()
            launcher.wait(timeout=10)
