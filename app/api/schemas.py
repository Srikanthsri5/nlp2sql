"""API request/response models."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=3, examples=["Show unpaid invoices above 5 lakhs from last quarter"])
    explain: bool = Field(default=True, description="Include a plain-English explanation of the SQL")


class RetrieveRequest(BaseModel):
    question: str
    top_k: int | None = None



class ExecutionResult(BaseModel):
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    elapsed_ms: float
    truncated: bool


class QueryResponse(BaseModel):
    question: str
    sql: str
    summary: str
    explanation: str | None = None
    result: ExecutionResult
    schema_used: list[str]
    latency_ms: float


class ErrorResponse(BaseModel):
    error: str
    code: str
    detail: dict[str, Any] | None = None
    request_id: str

