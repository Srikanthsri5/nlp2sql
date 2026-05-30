"""Typed exceptions so the API can map failures to clean HTTP responses."""
from __future__ import annotations


class Nlp2SqlError(Exception):
    """Base class for all pipeline errors."""

    http_status = 500
    code = "internal_error"

    def __init__(self, message: str, *, detail: dict | None = None):
        super().__init__(message)
        self.message = message
        self.detail = detail or {}


class RetrievalError(Nlp2SqlError):
    http_status = 502
    code = "retrieval_failed"


class SQLGenerationError(Nlp2SqlError):
    http_status = 502
    code = "sql_generation_failed"


class SQLValidationError(Nlp2SqlError):
    """Raised when generated SQL fails safety / structural validation."""

    http_status = 400
    code = "unsafe_or_invalid_sql"


class SQLExecutionError(Nlp2SqlError):
    http_status = 400
    code = "sql_execution_failed"


