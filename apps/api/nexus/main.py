"""INSTINCT NEXUS API — modular monolith (section 23)."""

from __future__ import annotations

import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from nexus import audit, db
from nexus.api import agents, approvals, assistant, auth, billing, hooks, insights, knowledge, labs, missions, ops
from nexus.config import get_settings
from nexus.llm.provider import provider_status

log = logging.getLogger("nexus")
API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    s = get_settings()
    from nexus import migrate, observability

    observability.init("api")

    migrate.upgrade()
    worker = None
    if s.inprocess_worker and s.env != "test":
        from nexus.workers.runner import Worker

        worker = Worker()
        worker.start()
    log.info("INSTINCT NEXUS API ready — env=%s ai=%s", s.env, provider_status()["provider"])
    yield
    if worker:
        worker.stop()


app = FastAPI(
    title="INSTINCT NEXUS API",
    version="0.1.0",
    description="Modular AI work environment — missions, engines, approvals, knowledge, audit.",
    lifespan=lifespan,
    openapi_url=f"{API_PREFIX}/openapi.json",
    docs_url=f"{API_PREFIX}/docs",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Workspace-Id", "Idempotency-Key", "X-Request-Id"],
)


@app.middleware("http")
async def trace_and_headers(request: Request, call_next):
    trace = request.headers.get("x-request-id") or uuid.uuid4().hex
    token = audit.trace_id_var.set(trace)
    try:
        # CSRF hardening for cookie auth: state-changing requests must be JSON or multipart (forces CORS preflight).
        if request.method in ("POST", "PATCH", "DELETE") and request.url.path.startswith(API_PREFIX):
            ctype = request.headers.get("content-type", "")
            has_body = request.headers.get("content-length", "0") not in ("0", "")
            if has_body and not (ctype.startswith(("application/json", "multipart/form-data"))):
                return JSONResponse({"error": {"code": "unsupported_media_type", "message": "use application/json", "trace_id": trace}}, status_code=415)
        response = await call_next(request)
    finally:
        audit.trace_id_var.reset(token)
    response.headers["X-Request-Id"] = trace
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


def _error(status: int, code: str, message, request: Request) -> JSONResponse:
    trace = request.headers.get("x-request-id") or ""
    return JSONResponse({"error": {"code": code, "message": message, "trace_id": trace}, "detail": message}, status_code=status)


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    codes = {400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found", 402: "payment_required", 409: "conflict", 413: "too_large", 415: "unsupported_media_type", 422: "invalid", 429: "rate_limited"}
    return _error(exc.status_code, codes.get(exc.status_code, "error"), exc.detail, request)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    msgs = [f"{'.'.join(str(p) for p in e['loc'][1:])}: {e['msg']}" for e in exc.errors()]
    return _error(422, "invalid", "; ".join(msgs), request)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("unhandled error")
    return _error(500, "internal", "internal error", request)


for r in (auth.router, missions.router, approvals.router, agents.router, knowledge.router, labs.router, ops.router, insights.router, hooks.router, assistant.router, billing.router):
    app.include_router(r, prefix=API_PREFIX)


@app.get(f"{API_PREFIX}/health", tags=["system"])
def health():
    try:
        with db.engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        database = "ok"
    except Exception as e:  # pragma: no cover
        database = f"error: {type(e).__name__}"
    return {"status": "ok" if database == "ok" else "degraded", "database": database, "ai": provider_status(), "version": app.version}
