"""End-to-end orchestration:

  question
    -> schema retrieval (FAISS semantic search)
    -> SQL generation (LLM or template)
    -> validation / safety
    -> execution
    -> business summary + explanation
"""
from __future__ import annotations

import time

from app.core.logging_config import get_logger
from app.services import response_builder, sql_executor, sql_generator, sql_validator
from app.services.schema_retriever import get_retriever

log = get_logger(__name__)


def answer(question: str, explain: bool = True) -> dict:
    t0 = time.perf_counter()
    retriever = get_retriever()

    # 1) retrieve relevant schema
    retrieval = retriever.retrieve(question)
    allowed = {t["name"] for t in retrieval["tables"]}
    materialized = {t["name"] for t in retrieval["tables"] if t.get("materialized")}

    # 2) generate SQL
    gen = sql_generator.generate(question, retrieval)

    # 3) validate SQL safety
    v = sql_validator.validate(gen["sql"], allowed, materialized)

    # 4) execute query
    result = sql_executor.execute(v["safe_sql"])

    # 5) build response
    summary = response_builder.summarize(question, v["safe_sql"], result)
    explanation = response_builder.explain(v["safe_sql"]) if explain else None

    return {
        "question": question,
        "sql": v["safe_sql"],
        "summary": summary,
        "explanation": explanation,
        "result": result,
        "schema_used": [t["name"] for t in retrieval["tables"]],
        "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
    }

