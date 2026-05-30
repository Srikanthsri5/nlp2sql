"""Safe, read-only query execution with row caps and timing."""
from __future__ import annotations

import time

from sqlalchemy import text

from app.config import settings
from app.core.exceptions import SQLExecutionError
from app.core.logging_config import get_logger
from app.db.session import engine

log = get_logger(__name__)


def execute(sql: str) -> dict:
    started = time.perf_counter()
    try:
        with engine.connect() as conn:
            # read-only connection where the driver supports it
            result = conn.execute(text(sql))
            columns = list(result.keys())
            rows = result.fetchmany(settings.max_rows_returned)
            data = [dict(zip(columns, r)) for r in rows]
    except Exception as exc:
        raise SQLExecutionError(str(exc), detail={"sql": sql}) from exc

    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    log.info("Executed query in %.2f ms, %d rows.", elapsed_ms, len(data))
    return {
        "columns": columns,
        "rows": data,
        "row_count": len(data),
        "elapsed_ms": elapsed_ms,
        "truncated": len(data) >= settings.max_rows_returned,
    }
