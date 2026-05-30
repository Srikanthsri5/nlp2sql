"""FastAPI application entrypoint."""
from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.config import settings
from app.core.exceptions import Nlp2SqlError
from app.core.logging_config import configure_logging, get_logger, new_request_id, request_id_ctx

configure_logging()
log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.services.schema_retriever import get_retriever
    get_retriever()  # build the FAISS index at boot
    log.info("Startup complete: %s", settings.app_name)
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Enterprise NLP-to-SQL platform: natural-language business "
                "questions -> retrieved schema -> safe optimized SQL -> results.",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def request_context(request: Request, call_next):
    rid = new_request_id()
    start = time.perf_counter()
    log.info("-> %s %s", request.method, request.url.path)
    response = await call_next(request)
    elapsed = round((time.perf_counter() - start) * 1000, 2)
    response.headers["x-request-id"] = rid
    log.info("<- %s %s [%s] %.2f ms", request.method, request.url.path,
             response.status_code, elapsed)
    return response


@app.exception_handler(Nlp2SqlError)
async def domain_error_handler(request: Request, exc: Nlp2SqlError):
    log.warning("Domain error [%s]: %s", exc.code, exc.message)
    return JSONResponse(
        status_code=exc.http_status,
        content={"error": exc.message, "code": exc.code,
                 "detail": exc.detail, "request_id": request_id_ctx.get()},
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    log.exception("Unhandled error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "code": "internal_error",
                 "detail": {}, "request_id": request_id_ctx.get()},
    )



app.include_router(router, prefix="/api/v1")


@app.get("/", tags=["system"])
def root() -> dict:
    return {"service": settings.app_name, "docs": "/docs", "health": "/api/v1/health"}
