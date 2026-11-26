import asyncio
import csv
import hashlib
import io
import json
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse, Response, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from apps.api.store import database, event, initialize, now, rows
from packages.agent_runtime.core import abnormal, gemini, simulate
from packages.agent_runtime.workflow import run_workflow
from packages.retrieval.core import search
from packages.evaluation.core import evaluate
from packages.telemetry.core import configure, span
from services.demo.main import FAULTS, Fault

SERVICES = ["gateway", "orders", "payments", "inventory", "notifications", "database"]
EDGES = [
    ["gateway", "orders"],
    ["gateway", "payments"],
    ["gateway", "inventory"],
    ["orders", "database"],
    ["orders", "notifications"],
]
tasks = {}
controller_lock = asyncio.Lock()


@asynccontextmanager
async def lifespan(app):
    configure()
    initialize()
    yield
    for task in list(tasks.values()):
        task.cancel()
    await asyncio.gather(*list(tasks.values()), return_exceptions=True)


app = FastAPI(title="Sentinel Incident Console", lifespan=lifespan)
api = "/api/v1"


class BodyLimit:
    """Bound request memory before Starlette parses an application payload."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {
            "POST",
            "PUT",
            "PATCH",
            "DELETE",
        }:
            await self.app(scope, receive, send)
            return
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > 128_000:
                response = JSONResponse(
                    status_code=413,
                    content={
                        "code": "body_too_large",
                        "message": "Request exceeds 128 KB",
                    },
                )
                await response(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        async def replay():
            nonlocal body
            if body is None:
                return await receive()
            payload = bytes(body)
            body = None
            return {"type": "http.request", "body": payload, "more_body": False}

        await self.app(scope, replay, send)


app.add_middleware(BodyLimit)


@app.middleware("http")
async def local_boundary(request: Request, call_next):
    request_id = secrets.token_hex(8)
    request.state.request_id = request_id

    def fail(status, message, code=None):
        return JSONResponse(
            status_code=status,
            content={
                "code": code or f"http_{status}",
                "message": message,
                "request_id": request_id,
            },
        )

    origin = request.headers.get("origin")
    host = request.headers.get("host", "")
    allowed = os.getenv(
        "SENTINEL_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver"
    ).split(",")
    if host.split(":")[0] not in allowed:
        return fail(403, "Host is outside the local demo allowlist")
    if origin and origin not in {
        f"http://{host}",
        f"https://{host}",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    }:
        return fail(403, "Cross-origin request refused")
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        if request.headers.get("x-sentinel-role") is None:
            return fail(403, "Demo role header required")
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(HTTPException)
async def error(request, exc):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": f"http_{exc.status_code}",
            "message": exc.detail,
            "request_id": request.state.request_id,
        },
    )


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return JSONResponse(
        status_code=422,
        content={
            "code": "validation_error",
            "message": "Request validation failed",
            "request_id": request.state.request_id,
            "details": [
                {"field": ".".join(map(str, item["loc"])), "rule": item["type"]}
                for item in exc.errors()
            ],
        },
    )


@app.exception_handler(httpx.HTTPError)
async def demo_unavailable(request, exc):
    return JSONResponse(
        status_code=503,
        content={
            "code": "demo_unavailable",
            "message": "Synthetic checkout target unavailable or revision changed",
        },
    )


def roles(*allowed):
    def check(x_sentinel_role: str = Header(default="viewer")):
        if x_sentinel_role not in allowed:
            raise HTTPException(403, "Selected demo role cannot perform this action")
        return x_sentinel_role

    return check


investigator = roles("investigator", "admin")
approver = roles("approver", "admin")


async def demo(method, path, payload=None):
    base = os.getenv("DEMO_URL", "http://127.0.0.1:8101")
    async with httpx.AsyncClient(base_url=base, timeout=4, trust_env=False) as client:
        response = await client.request(method, path, json=payload)
        if response.status_code == 409:
            raise HTTPException(409, "Synthetic target revision changed")
        response.raise_for_status()
        return response.json()


def one(db, table, identifier):
    # Table names are internal constants supplied exclusively by routes.
    result = rows(db, f"SELECT * FROM {table} WHERE id=?", (identifier,))
    if not result:
        raise HTTPException(404, "Record not found")
    return result[0]


def unpack(record, *keys):
    for key in keys:
        if record[key] is not None:
            record[key] = json.loads(record[key])
    return record


async def probe(identifier, phase):
    with span("checkout.probe", {"sentinel.phase": phase}):
        result = await demo("GET", "/checkout")
    with database(write=True) as db:
        for sample in result["samples"]:
            db.execute(
                """INSERT INTO observations(incident,observed,phase,service,status,message,
                          duration_ms,trace) VALUES(?,?,?,?,?,?,?,?)""",
                (
                    identifier,
                    now(),
                    phase,
                    sample["service"],
                    sample["status"],
                    sample["message"],
                    sample["duration_ms"],
                    result["trace"],
                ),
            )
        observations = rows(
            db,
            "SELECT * FROM observations WHERE incident=? ORDER BY id DESC LIMIT 6",
            (identifier,),
        )
    return result["revision"], list(reversed(observations))


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
async def ready():
    with database() as db:
        db.execute("SELECT id FROM incidents LIMIT 1")
    await demo("GET", "/health")
    return {"status": "ready"}


@app.get(api + "/settings")
def settings():
    return {
        "mode": "local demo",
        "storage": "SQLite",
        "model": os.getenv("SENTINEL_MODEL"),
        "cloud_writes": False,
    }


@app.get(api + "/topology")
def topology():
    return {"services": SERVICES, "edges": EDGES}


@app.get(api + "/scenarios")
def scenarios():
    return [
        {"id": identifier, "label": identifier.replace("_", " ").title()}
        for identifier in ["healthy", *FAULTS]
    ]


class Injection(BaseModel):
    fault: Fault


@app.post(api + "/scenarios", status_code=201)
async def inject(body: Injection, actor: str = Depends(investigator)):
    async with controller_lock:
        result = await demo("PUT", "/control", {"fault": body.fault})
        identifier = secrets.token_hex(12)
        with database(write=True) as db:
            db.execute(
                "INSERT INTO incidents(id,created,revision,status) VALUES(?,?,?,?)",
                (identifier, now(), result["revision"], "open"),
            )
            event(
                db,
                identifier,
                actor,
                "scenario_started",
                {"revision": result["revision"]},
            )
        try:
            await probe(identifier, "alert")
        except (httpx.HTTPError, HTTPException):
            with database(write=True) as db:
                db.execute(
                    "UPDATE incidents SET status='failed' WHERE id=?", (identifier,)
                )
                event(db, identifier, actor, "initial_probe_failed", {})
            raise
    return {"id": identifier}


@app.get(api + "/incidents")
def incidents(before: str | None = None, limit: int = Query(50, ge=1, le=100)):
    with database() as db:
        return rows(
            db,
            """SELECT id,created,revision,status,provider,finding FROM incidents WHERE (? IS NULL OR created < ?)
                           ORDER BY created DESC,id DESC LIMIT ?""",
            (before, before, limit),
        )


@app.get(api + "/incidents/{identifier}")
def detail(identifier: str):
    with database() as db:
        incident = unpack(
            one(db, "incidents", identifier), "finding", "runbook_references"
        )
        incident["can_resume"] = (
            bool(incident.pop("investigation_attempt"))
            and incident["status"] == "failed"
        )
        incident["runbook_references"] = incident["runbook_references"] or []
        incident["observations"] = rows(
            db, "SELECT * FROM observations WHERE incident=? ORDER BY id", (identifier,)
        )
        incident["proposals"] = [
            unpack(item, "payload")
            for item in rows(
                db,
                "SELECT * FROM proposals WHERE incident=? ORDER BY rowid DESC",
                (identifier,),
            )
        ]
    return incident


class Investigation(BaseModel):
    provider: str = Field(default="simulator", pattern="^(simulator|gemini)$")


async def investigate(identifier, provider, attempt, resume=False):
    def record(kind, detail):
        with database(write=True) as db:
            event(db, identifier, "worker", kind, detail)

    async def collect():
        revision, evidence = await probe(identifier, "investigation")
        with database() as db:
            if revision != one(db, "incidents", identifier)["revision"]:
                raise ValueError("Target revision changed since alert")
        record(
            "observations_collected",
            {"evidence_ids": [sample["id"] for sample in evidence]},
        )
        return evidence

    async def retrieve_context(evidence):
        query = " ".join(
            f"{item['service']} {item['message']}"
            for item in evidence
            if abnormal(item)
        )
        with span("incident.retrieve_runbooks"):
            references = await asyncio.to_thread(search_runbooks, query[:450], 3)
        record("runbooks_retrieved", {"chunk_ids": [item["id"] for item in references]})
        return references

    async def diagnose(selected_provider, evidence, references):
        return (
            await gemini(evidence, references)
            if selected_provider == "gemini"
            else simulate(evidence)
        )

    try:
        with span(
            "incident.investigate",
            {"sentinel.incident_id": identifier, "sentinel.provider": provider},
        ):
            result = await run_workflow(
                attempt, provider, collect, retrieve_context, diagnose, resume
            )
            finding = result["finding"]
            references = result.get("references", [])
            with database(write=True) as db:
                db.execute(
                    "UPDATE incidents SET status='completed',finding=?,runbook_references=? WHERE id=?",
                    (json.dumps(finding), json.dumps(references), identifier),
                )
                event(
                    db,
                    identifier,
                    "worker",
                    "finding_validated",
                    {"service": finding["service"]},
                )
    except Exception as exc:
        with database(write=True) as db:
            db.execute("UPDATE incidents SET status='failed' WHERE id=?", (identifier,))
            event(
                db,
                identifier,
                "worker",
                "investigation_failed",
                {"error": type(exc).__name__},
            )
    finally:
        if tasks.get(identifier) is asyncio.current_task():
            tasks.pop(identifier, None)


@app.post(api + "/incidents/{identifier}/investigate", status_code=202)
async def start(
    identifier: str, body: Investigation, actor: str = Depends(investigator)
):
    return queue_investigation(identifier, actor, body.provider)


@app.post(api + "/incidents/{identifier}/resume", status_code=202)
async def resume_investigation(identifier: str, actor: str = Depends(investigator)):
    return queue_investigation(identifier, actor)


def queue_investigation(identifier, actor, provider=None):
    resume = provider is None
    if identifier in tasks:
        raise HTTPException(409, "Investigation task is still active")
    if len(tasks) >= 4:
        raise HTTPException(429, "Local investigation capacity reached")
    with database(write=True) as db:
        incident = one(db, "incidents", identifier)
        if resume:
            attempt = incident["investigation_attempt"]
            provider = incident["provider"]
            if incident["status"] != "failed" or not attempt:
                raise HTTPException(409, "No failed investigation attempt to resume")
        elif incident["status"] in {"open", "failed", "cancelled"}:
            attempt = secrets.token_hex(16)
        else:
            raise HTTPException(409, "Investigation already running or complete")
        ensure_provider(provider)
        db.execute(
            """UPDATE incidents SET status='running',provider=?,investigation_attempt=?
               WHERE id=?""",
            (provider, attempt, identifier),
        )
        event(
            db,
            identifier,
            actor,
            "investigation_resumed" if resume else "investigation_started",
            {"provider": provider},
        )
    tasks[identifier] = asyncio.create_task(
        investigate(identifier, provider, attempt, resume)
    )
    return {"id": identifier, "status": "running"}


def ensure_provider(provider):
    if provider == "gemini":
        import importlib.util

        if (
            not os.getenv("SENTINEL_MODEL")
            or importlib.util.find_spec("google") is None
            or (importlib.util.find_spec("google.adk") is None)
        ):
            raise HTTPException(
                503, "Install the ADK environment and configure SENTINEL_MODEL"
            )


@app.post(api + "/incidents/{identifier}/cancel")
async def cancel(identifier: str, actor: str = Depends(investigator)):
    with database(write=True) as db:
        if one(db, "incidents", identifier)["status"] != "running":
            raise HTTPException(409, "Investigation is not running")
        db.execute("UPDATE incidents SET status='cancelled' WHERE id=?", (identifier,))
        event(db, identifier, actor, "investigation_cancelled", {})
    task = tasks.get(identifier)
    if task:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        if tasks.get(identifier) is task:
            tasks.pop(identifier, None)
    return {"status": "cancelled"}


@app.get(api + "/incidents/{identifier}/events")
async def stream(
    identifier: str, request: Request, last_event_id: int = Header(default=0, ge=0)
):
    with database() as db:
        one(db, "incidents", identifier)

    async def generate():
        cursor = last_event_id
        for _ in range(30):
            if await request.is_disconnected():
                return
            with database() as db:
                batch = rows(
                    db,
                    "SELECT * FROM events WHERE incident=? AND id>? ORDER BY id LIMIT 100",
                    (identifier, cursor),
                )
            for item in batch:
                cursor = item["id"]
                yield f"id: {cursor}\ndata: {json.dumps(unpack(item, 'detail'))}\n\n"
            if not batch:
                yield ": heartbeat\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get(api + "/audit")
def audit(incident: str | None = None):
    with database() as db:
        return [
            unpack(item, "detail")
            for item in rows(
                db,
                "SELECT * FROM events WHERE (? IS NULL OR incident=?) ORDER BY id DESC LIMIT 100",
                (incident, incident),
            )
        ]


def digest(payload):
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


@app.post(api + "/incidents/{identifier}/proposals", status_code=201)
def propose(identifier: str, actor: str = Depends(investigator)):
    with database(write=True) as db:
        incident = unpack(one(db, "incidents", identifier), "finding")
        if (
            incident["status"] != "completed"
            or incident["finding"]["service"] == "unknown"
        ):
            raise HTTPException(409, "A validated abnormal finding is required")
        db.execute(
            """UPDATE proposals SET state='expired'
                      WHERE incident=? AND state IN ('proposed','approved') AND expires<=?""",
            (identifier, now()),
        )
        if rows(
            db,
            """SELECT id FROM proposals WHERE incident=?
                       AND state IN ('proposed','approved','executing','verified','uncertain')""",
            (identifier,),
        ):
            raise HTTPException(409, "Existing proposal must be resolved")
        proposal_id = secrets.token_hex(12)
        expires = (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat()
        payload = {
            "operation": "restore_demo_baseline",
            "target": "synthetic-checkout",
            "expected_revision": incident["revision"],
            "desired_fault": "healthy",
            "evidence_ids": incident["finding"]["evidence_ids"],
            "expires": expires,
            "rollback": "Restore previous synthetic fault if verification fails",
            "risk": "Changes the shared local synthetic checkout target",
        }
        db.execute(
            "INSERT INTO proposals VALUES(?,?,?,?,?,?,NULL)",
            (
                proposal_id,
                identifier,
                "proposed",
                digest(payload),
                json.dumps(payload),
                expires,
            ),
        )
        event(db, identifier, actor, "proposal_created", {"proposal_id": proposal_id})
    return {"id": proposal_id}


class Review(BaseModel):
    digest: str = Field(pattern="^[a-f0-9]{64}$")
    decision: str = Field(pattern="^(approve|reject)$")
    reason: str = Field(min_length=3, max_length=300)


@app.post(api + "/proposals/{identifier}/review")
def review(identifier: str, body: Review, actor: str = Depends(approver)):
    with database(write=True) as db:
        proposal = one(db, "proposals", identifier)
        if proposal["state"] != "proposed" or proposal["expires"] <= now():
            raise HTTPException(409, "Proposal is stale or already reviewed")
        if not secrets.compare_digest(proposal["digest"], body.digest):
            raise HTTPException(409, "Proposal digest differs from reviewed content")
        status = "approved" if body.decision == "approve" else "rejected"
        db.execute(
            "UPDATE proposals SET state=?,approver=? WHERE id=?",
            (status, actor, identifier),
        )
        event(
            db,
            proposal["incident"],
            actor,
            status,
            {"proposal_id": identifier, "digest": body.digest, "reason": body.reason},
        )
    return {"state": status}


@app.post(api + "/proposals/{identifier}/execute")
async def execute(identifier: str, actor: str = Depends(approver)):
    async with controller_lock:
        with database(write=True) as db:
            proposal = unpack(one(db, "proposals", identifier), "payload")
            payload = proposal["payload"]
            if (
                proposal["state"] != "approved"
                or proposal["expires"] <= now()
                or proposal["digest"] != digest(payload)
                or payload["operation"] != "restore_demo_baseline"
                or payload["target"] != "synthetic-checkout"
                or payload["desired_fault"] != "healthy"
            ):
                raise HTTPException(409, "An exact, fresh approval is required")
            db.execute(
                "UPDATE proposals SET state='executing' WHERE id=?", (identifier,)
            )
            event(
                db,
                proposal["incident"],
                actor,
                "execution_started",
                {"proposal_id": identifier},
            )
        outcome = "uncertain"
        try:
            previous = await demo("GET", "/control")
            if previous["revision"] != payload["expected_revision"]:
                outcome = "stale"
            else:
                applied = await demo(
                    "PUT",
                    "/control",
                    {"fault": "healthy", "expected_revision": previous["revision"]},
                )
                try:
                    revision, observations = await probe(
                        proposal["incident"], "verification"
                    )
                    verified = (
                        revision == applied["revision"]
                        and len(observations) == len(SERVICES)
                        and all(not abnormal(sample) for sample in observations)
                    )
                except httpx.HTTPError:
                    verified = False
                if verified:
                    outcome = "verified"
                else:
                    await demo(
                        "PUT",
                        "/control",
                        {
                            "fault": previous["fault"],
                            "expected_revision": applied["revision"],
                        },
                    )
                    outcome = "rolled_back"
        except (httpx.HTTPError, HTTPException):
            # A transport error can happen after an external mutation. Do not retry.
            pass
        finally:
            with database(write=True) as db:
                db.execute(
                    "UPDATE proposals SET state=? WHERE id=?", (outcome, identifier)
                )
                event(
                    db,
                    proposal["incident"],
                    actor,
                    outcome,
                    {"proposal_id": identifier},
                )
    return {"state": outcome}


@app.get(api + "/incidents/{identifier}/export")
def export(identifier: str):
    data = detail(identifier)
    lines = [
        f"# Checkout incident {identifier}",
        "",
        f"- Created {data['created']}",
        f"- Investigation {data['status']}",
        f"- Provider {data['provider'] or 'none'}",
        "",
        "## Finding",
        "",
        (data["finding"] or {}).get("summary", "No finding"),
        "",
        "## Observations",
        "",
    ]
    for item in data["observations"]:
        lines.append(
            f"- #{item['id']} · {item['observed']} · {item['phase']} · {item['service']}"
            f" · HTTP {item['status']} · {item['duration_ms']} ms · {item['message']}"
        )
    if data["runbook_references"]:
        lines += ["", "## Retrieved runbook references", ""]
        lines.extend(
            f"- Chunk {item['id']} · offset {item['offset']} · SHA-256 {item['checksum']} · score {item['score']}"
            for item in data["runbook_references"]
        )
    lines += ["", "## Remediation", ""]
    lines += [
        f"- {item['id']} · {item['state']} · digest {item['digest']}"
        for item in data["proposals"]
    ]
    return Response(
        "\n".join(lines) + "\n",
        media_type="text/markdown",
        headers={
            "Content-Disposition": f'attachment; filename="incident-{identifier}.md"'
        },
    )


class Document(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    body: str = Field(min_length=1, max_length=16000)


@app.get(api + "/documents")
def documents():
    with database() as db:
        return rows(
            db,
            "SELECT id,title,checksum,created FROM documents ORDER BY id DESC LIMIT 100",
        )


@app.post(api + "/documents", status_code=201)
def add_document(body: Document, actor: str = Depends(investigator)):
    fingerprint = hashlib.sha256(body.body.encode()).hexdigest()
    with database(write=True) as db:
        if rows(db, "SELECT id FROM documents WHERE checksum=?", (fingerprint,)):
            raise HTTPException(409, "Identical document already exists")
        if db.execute("SELECT COUNT(*) FROM documents").fetchone()[0] >= 100:
            raise HTTPException(409, "Local document capacity reached")
        cursor = db.execute(
            "INSERT INTO documents(title,checksum,body,created) VALUES(?,?,?,?)",
            (body.title, fingerprint, body.body, now()),
        )
        event(db, None, actor, "document_added", {"document_id": cursor.lastrowid})
        return {"id": cursor.lastrowid}


@app.get(api + "/documents/search")
def retrieve(q: str = Query(min_length=1, max_length=200)):
    return search_runbooks(q)


def search_runbooks(q, limit=6):
    chunks = []
    with database() as db:
        for doc in rows(db, "SELECT * FROM documents ORDER BY id LIMIT 100"):
            for offset in range(0, len(doc["body"]), 700):
                chunks.append(
                    {
                        "id": f"{doc['id']}:{offset}",
                        "title": doc["title"],
                        "offset": offset,
                        "checksum": doc["checksum"],
                        "text": doc["body"][offset : offset + 850],
                    }
                )
    return search(q, chunks, limit)


@app.delete(api + "/documents/{identifier}", status_code=204)
def remove_document(identifier: int, actor: str = Depends(investigator)):
    with database(write=True) as db:
        one(db, "documents", identifier)
        db.execute("DELETE FROM documents WHERE id=?", (identifier,))
        event(db, None, actor, "document_deleted", {"document_id": identifier})
    return Response(status_code=204)


class Benchmark(BaseModel):
    seed: int = Field(default=42, ge=0, le=4294967295)


@app.post(api + "/benchmarks", status_code=201)
def benchmark(body: Benchmark, actor: str = Depends(investigator)):
    result = evaluate(body.seed)
    with database(write=True) as db:
        cursor = db.execute(
            "INSERT INTO benchmarks(created,result) VALUES(?,?)",
            (now(), json.dumps(result)),
        )
        event(
            db, None, actor, "benchmark_completed", {"benchmark_id": cursor.lastrowid}
        )
        return {"id": cursor.lastrowid, **result}


@app.get(api + "/benchmarks")
def benchmarks():
    with database() as db:
        return rows(db, "SELECT id,created FROM benchmarks ORDER BY id DESC LIMIT 100")


@app.get(api + "/benchmarks/{identifier}")
def benchmark_detail(identifier: int):
    with database() as db:
        result = unpack(one(db, "benchmarks", identifier), "result")
        return {"id": identifier, "created": result["created"], **result["result"]}


@app.get(api + "/benchmarks/{identifier}/export")
def benchmark_export(identifier: int):
    records = benchmark_detail(identifier)["cases"]
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(records[0]))
    writer.writeheader()
    writer.writerows(records)
    return Response(
        output.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="benchmark-{identifier}.csv"'
        },
    )


dist = Path(__file__).resolve().parents[1] / "web" / "dist"
if dist.exists():
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    def console():
        return FileResponse(dist / "index.html")
