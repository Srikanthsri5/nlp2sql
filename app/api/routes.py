"""REST endpoints."""
from __future__ import annotations

from fastapi import APIRouter

from app.api.schemas import (QueryRequest, QueryResponse, RetrieveRequest)
from app.core.logging_config import get_logger
from app.db.session import healthcheck
from app.services import pipeline
from app.services.llm_client import get_llm
from app.services.schema_retriever import get_retriever

log = get_logger(__name__)
router = APIRouter()


@router.get("/health", tags=["system"])
def health() -> dict:
    retriever = get_retriever()
    return {
        "status": "ok",
        "database": "up" if healthcheck() else "down",
        "tables_indexed": len(retriever.tables),
        "embedding_backend": retriever.embedder.backend,
        "llm_provider": get_llm().provider,
    }


@router.post("/query", response_model=QueryResponse, tags=["nlp2sql"])
def query(req: QueryRequest) -> dict:
    """Convert a natural-language business question to SQL, execute it safely,
    and return business-friendly results."""
    return pipeline.answer(req.question, explain=req.explain)


@router.post("/retrieve", tags=["nlp2sql"])
def retrieve(req: RetrieveRequest) -> dict:
    """Inspect which tables the retriever surfaces for a question (debugging /
    transparency for the retrieval layer)."""
    r = get_retriever().retrieve(req.question, top_k=req.top_k)
    return {
        "question": req.question,
        "tables": [{"name": t["name"], "domain": t["domain"],
                    "materialized": t.get("materialized", False)}
                   for t in r["tables"]],
        "top_score": round(r["top_score"], 4),
    }



@router.get("/schema/{table_name}", tags=["schema"])
def table_schema(table_name: str) -> dict:
    retriever = get_retriever()
    t = retriever.by_name.get(table_name)
    if not t:
        return {"error": f"table '{table_name}' not found"}
    return t

