"""Checkpointed read-only investigations. Remediation is outside the graph."""

import asyncio
import os
from contextlib import asynccontextmanager
from typing import TypedDict

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph

from packages.agent_runtime.core import Finding, abnormal, validate

WORKFLOW_VERSION = 1
postgres_setup_lock = asyncio.Lock()


class InvestigationState(TypedDict, total=False):
    provider: str
    evidence: list[dict]
    references: list[dict]
    candidate: dict
    finding: dict


@asynccontextmanager
async def checkpoint_store():
    postgres = os.getenv("SENTINEL_CHECKPOINT_POSTGRES_DSN")
    if postgres:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        async with AsyncPostgresSaver.from_conn_string(postgres) as saver:
            async with postgres_setup_lock:
                await saver.setup()
            yield saver
    else:
        db = os.getenv("SENTINEL_DB", "sentinel.sqlite3")
        async with AsyncSqliteSaver.from_conn_string(db + ".graph.sqlite3") as saver:
            yield saver


def compile_workflow(saver, collect, retrieve, diagnose):
    async def collect_evidence(state):
        return {"evidence": await collect()}

    async def retrieve_runbooks(state):
        return {"references": await retrieve(state["evidence"])}

    async def diagnose_incident(state):
        candidate = await diagnose(
            state["provider"], state["evidence"], state["references"]
        )
        return {"candidate": candidate.model_dump()}

    def abstain(state):
        return {
            "candidate": Finding(
                service="unknown",
                summary="No abnormal checkout sample supports a diagnosis.",
                evidence_ids=[],
            ).model_dump()
        }

    def validate_finding(state):
        finding = validate(
            Finding.model_validate(state["candidate"]), state["evidence"]
        )
        return {"finding": finding.model_dump()}

    graph = StateGraph(InvestigationState)
    graph.add_node("collect_evidence", collect_evidence)
    graph.add_node("retrieve_runbooks", retrieve_runbooks)
    graph.add_node("diagnose", diagnose_incident)
    graph.add_node("abstain", abstain)
    graph.add_node("validate_finding", validate_finding)
    graph.add_edge(START, "collect_evidence")
    graph.add_conditional_edges(
        "collect_evidence",
        lambda state: (
            "retrieve_runbooks" if any(map(abnormal, state["evidence"])) else "abstain"
        ),
        {"retrieve_runbooks": "retrieve_runbooks", "abstain": "abstain"},
    )
    graph.add_edge("retrieve_runbooks", "diagnose")
    graph.add_edge("diagnose", "validate_finding")
    graph.add_edge("abstain", "validate_finding")
    graph.add_edge("validate_finding", END)
    return graph.compile(checkpointer=saver)


def thread_config(attempt):
    return {
        "configurable": {"thread_id": f"investigation-v{WORKFLOW_VERSION}:{attempt}"}
    }


async def run_workflow(attempt, provider, collect, retrieve, diagnose, resume=False):
    async with checkpoint_store() as saver:
        graph = compile_workflow(saver, collect, retrieve, diagnose)
        config = thread_config(attempt)
        if resume:
            previous = await graph.aget_state(config)
            if previous.values.get("finding") and not previous.next:
                return previous.values
            if previous.next:
                return await graph.ainvoke(None, config, durability="sync")
        return await graph.ainvoke({"provider": provider}, config, durability="sync")
