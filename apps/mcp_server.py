"""Local stdio MCP bridge exposing read-only Sentinel context."""

import os
from typing import Annotated

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from packages.agent_runtime.core import Finding

server = FastMCP("Sentinel incident context")
read_only = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, openWorldHint=False
)


class RunbookResults(BaseModel):
    passages: list[dict]


class IncidentContext(BaseModel):
    id: str
    status: str
    finding: Finding | None
    evidence: list[dict]


async def read_api(path, params=None):
    port = int(os.getenv("SENTINEL_API_PORT", "8100"))
    async with httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{port}/api/v1/", timeout=5, trust_env=False
    ) as client:
        response = await client.get(path, params=params)
        if response.status_code == 404:
            raise ValueError("Sentinel record not found")
        response.raise_for_status()
        return response.json()


@server.tool(annotations=read_only)
async def search_runbooks(
    query: Annotated[str, Field(min_length=1, max_length=200)],
) -> RunbookResults:
    """Search synthetic Sentinel runbook passages by keyword."""
    return RunbookResults(passages=await read_api("documents/search", {"q": query}))


@server.tool(annotations=read_only)
async def incident_context(
    incident_id: Annotated[str, Field(pattern="^[a-f0-9]{24}$")],
) -> IncidentContext:
    """Read a synthetic Sentinel finding and its cited telemetry."""
    incident = await read_api("incidents/" + incident_id)
    finding = incident["finding"]
    cited = set((finding or {}).get("evidence_ids", []))
    return IncidentContext(
        id=incident["id"],
        status=incident["status"],
        finding=finding,
        evidence=[item for item in incident["observations"] if item["id"] in cited],
    )


if __name__ == "__main__":
    server.run(transport="stdio")
