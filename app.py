"""Small, local-only REST API for tracking security incidents."""
import json
import os
import re
import sqlite3
import time
from contextlib import asynccontextmanager, closing, contextmanager
from pathlib import Path
from threading import Lock
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field

Severity = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
Status = Literal["OPEN", "IN_PROGRESS", "RESOLVED"]
metrics = {"count": 0, "duration": 0.0, "errors": 0}
lock = Lock()


class Incident(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=1000)
    severity: Severity


class StatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Status


@contextmanager
def database():
    path = Path(os.getenv("INCIDENT_DB_PATH", "data/incidents.db"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=5)) as conn, conn:
        conn.row_factory = sqlite3.Row
        yield conn


@asynccontextmanager
async def lifespan(_app):
    with database() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS incidents (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL,
            severity TEXT NOT NULL, status TEXT NOT NULL)""")
    yield


app = FastAPI(title="Security Incident API", version="1.0.0", lifespan=lifespan)


def log(event, **fields):
    print(json.dumps({"event": event, "timestamp": time.strftime(
        "%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **fields}), flush=True)


@app.middleware("http")
async def observe(request: Request, call_next):
    parent = request.headers.get("traceparent", "")
    match = re.fullmatch(r"00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})", parent)
    valid = match and int(match[1], 16) and int(match[2], 16)
    trace_id = match[1] if valid else uuid4().hex
    span_id = uuid4().hex[:16]
    start = time.perf_counter()
    fields = {"trace_id": trace_id, "span_id": span_id, "method": request.method}
    log("request_started", **fields)
    try:
        response = await call_next(request)
    except Exception as exc:
        log("request_exception", **fields, error_type=type(exc).__name__)
        response = JSONResponse({"detail": "Internal server error"}, status_code=500)
    elapsed = time.perf_counter() - start
    route = getattr(request.scope.get("route"), "path", "unmatched")
    with lock:
        metrics["count"] += 1
        metrics["duration"] += elapsed
        metrics["errors"] += int(response.status_code >= 400)
    log("request_error" if response.status_code >= 400 else "request_finished",
        **fields, route=route, status=response.status_code, duration_ms=round(elapsed * 1000, 2))
    response.headers["X-Request-ID"] = trace_id
    response.headers["traceparent"] = f"00-{trace_id}-{span_id}-{match[3] if valid else '00'}"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health():
    with database() as conn:
        conn.execute("SELECT id FROM incidents LIMIT 1").fetchone()
    return {"status": "ok"}


@app.get("/metrics", response_class=PlainTextResponse, include_in_schema=False)
def prometheus_metrics():
    with lock:
        n, duration, errors = metrics["count"], metrics["duration"], metrics["errors"]
    return PlainTextResponse(
        f"# TYPE http_requests_total counter\nhttp_requests_total {n}\n"
        f"# TYPE http_request_errors_total counter\nhttp_request_errors_total {errors}\n"
        "# TYPE http_request_duration_seconds summary\n"
        f"http_request_duration_seconds_count {n}\nhttp_request_duration_seconds_sum {duration}\n",
        media_type="text/plain; version=0.0.4")


@app.get("/incidents")
def list_incidents():
    with database() as conn:
        return [dict(row) for row in conn.execute("SELECT * FROM incidents ORDER BY rowid")]


@app.post("/incidents", status_code=201)
def create_incident(incident: Incident):
    item = {"id": str(uuid4()), **incident.model_dump(), "status": "OPEN"}
    with database() as conn:
        conn.execute("INSERT INTO incidents VALUES (:id,:title,:description,:severity,:status)", item)
    return item


@app.get("/incidents/{incident_id}")
def get_incident(incident_id: str):
    with database() as conn:
        row = conn.execute("SELECT * FROM incidents WHERE id=?", (incident_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Incident not found")
    return dict(row)


@app.patch("/incidents/{incident_id}")
def update_incident(incident_id: str, update: StatusUpdate):
    with database() as conn:
        result = conn.execute("UPDATE incidents SET status=? WHERE id=?", (update.status, incident_id))
        if not result.rowcount:
            raise HTTPException(404, "Incident not found")
        return dict(conn.execute("SELECT * FROM incidents WHERE id=?", (incident_id,)).fetchone())


@app.delete("/incidents/{incident_id}", status_code=204)
def delete_incident(incident_id: str):
    with database() as conn:
        if not conn.execute("DELETE FROM incidents WHERE id=?", (incident_id,)).rowcount:
            raise HTTPException(404, "Incident not found")
