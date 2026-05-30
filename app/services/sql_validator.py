"""SQL validation + safety layer.

Defends the database before any query runs:
  - single statement only
  - SELECT-only (no INSERT/UPDATE/DELETE/DDL/PRAGMA/etc.)
  - blocks stacked queries, comments, and obvious injection markers
  - rejects references to tables outside the retrieved/materialized set
  - enforces a row LIMIT
"""
from __future__ import annotations

import re

from app.config import settings
from app.core.exceptions import SQLValidationError

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|"
    r"attach|detach|pragma|vacuum|replace|merge|call|exec|execute|"
    r"copy|into\s+outfile|load_file)\b",
    re.IGNORECASE,
)
MULTI_STATEMENT = re.compile(r";\s*\S")
COMMENT = re.compile(r"(--|/\*|\*/|#)")
TABLE_REF = re.compile(r"\b(?:from|join)\s+([a-zA-Z_][\w]*)", re.IGNORECASE)


def validate(sql: str, allowed_tables: set[str], materialized_tables: set[str]) -> dict:
    issues: list[str] = []
    s = sql.strip()

    if not s:
        raise SQLValidationError("Empty SQL.")

    if not re.match(r"^(with|select)\b", s, re.IGNORECASE):
        raise SQLValidationError("Only SELECT/CTE queries are allowed.",
                                 detail={"sql": sql})

    if settings.allow_only_select and FORBIDDEN.search(s):
        raise SQLValidationError("Query contains a forbidden (write/DDL) keyword.",
                                 detail={"sql": sql})

    if MULTI_STATEMENT.search(s):
        raise SQLValidationError("Multiple statements are not allowed.", detail={"sql": sql})

    if COMMENT.search(s):
        raise SQLValidationError("SQL comments are not allowed.", detail={"sql": sql})

    # table whitelist check
    referenced = {t.lower() for t in TABLE_REF.findall(s)}
    unknown = referenced - {t.lower() for t in allowed_tables}
    if unknown:
        raise SQLValidationError(
            f"Query references tables outside the retrieved schema: {sorted(unknown)}",
            detail={"unknown_tables": sorted(unknown)},
        )
    non_materialized = referenced & ({t.lower() for t in allowed_tables} - {t.lower() for t in materialized_tables})
    if non_materialized:
        raise SQLValidationError(
            f"Query references non-materialized (metadata-only) tables: {sorted(non_materialized)}",
            detail={"non_materialized": sorted(non_materialized)},
        )

    # enforce LIMIT (skip pure single-aggregate queries)
    safe_sql = s
    is_aggregate_only = bool(re.search(r"^select\s+(count|sum|avg|min|max)\s*\(", s, re.IGNORECASE)) \
        and "group by" not in s.lower()
    if not is_aggregate_only and not re.search(r"\blimit\b", s, re.IGNORECASE):
        safe_sql = f"{s} LIMIT {settings.max_rows_returned}"
        issues.append(f"Added safety LIMIT {settings.max_rows_returned}.")

    return {"safe_sql": safe_sql, "issues": issues, "referenced_tables": sorted(referenced)}
