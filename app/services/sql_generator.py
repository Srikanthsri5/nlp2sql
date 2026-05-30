"""SQL generation engine.

Primary path: prompt an LLM with the *retrieved* schema subset, then extract the SQL.
Fallback path (no API key / offline): a deterministic template engine.
"""
from __future__ import annotations

import re

from app.config import settings
from app.core.exceptions import SQLGenerationError
from app.core.logging_config import get_logger
from app.services.llm_client import OFFLINE, get_llm

log = get_logger(__name__)

SYSTEM_PROMPT = """You are an expert analytics engineer that translates business \
questions into a SINGLE, safe, read-only SQL query.

Hard rules:
- Output ONLY SQL inside a ```sql code block. No prose.
- Use ONLY the tables and columns provided in the schema. Never invent names.
- Generate exactly one SELECT statement. No INSERT/UPDATE/DELETE/DDL.
- Always add a LIMIT (<= {max_rows}) unless the query is a single aggregate.
- Prefer explicit JOINs.
- Resolve currency words (lakh=100000, crore=10000000) into numbers.
- Use date functions compatible with the target dialect: {dialect}.
"""


def _dialect() -> str:
    return "postgresql" if settings.database_url.startswith("postgre") else "sqlite"


def _schema_block(tables: list[dict]) -> str:
    lines: list[str] = []
    for t in tables:
        cols = ", ".join(
            f"{c['name']} {c['type']}"
            + ("" if "fk" not in c else f" -> {c['fk']}")
            for c in t["columns"]
        )
        flag = "" if t.get("materialized") else "  -- (metadata only, not queryable)"
        lines.append(f"TABLE {t['name']} ({cols}){flag}")
    return "\n".join(lines)


def build_prompt(question: str, retrieval: dict) -> tuple[str, str]:
    system = SYSTEM_PROMPT.format(max_rows=settings.max_rows_returned, dialect=_dialect())
    parts = [
        f"Schema (only these tables exist for this question):\n{_schema_block(retrieval['tables'])}",
        f"Question: {question}\n\nReturn one SQL query."
    ]
    return system, "\n\n".join(parts)


_SQL_BLOCK = re.compile(r"```sql\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def _extract_sql(text: str) -> str:
    m = _SQL_BLOCK.search(text)
    sql = (m.group(1) if m else text).strip()
    sql = sql.strip("`").strip()
    if sql.endswith(";"):
        sql = sql[:-1]
    return sql.strip()


def generate(question: str, retrieval: dict) -> dict:
    """Returns {sql, method}."""
    system, user = build_prompt(question, retrieval)

    llm = get_llm()
    raw = llm.complete(system, user)
    if raw != OFFLINE:
        sql = _extract_sql(raw)
        if sql:
            return {"sql": sql, "method": f"llm:{llm.provider}"}
        log.warning("LLM returned empty SQL; using template fallback.")

    sql = _template_generate(question)
    if not sql:
        raise SQLGenerationError(
            "Could not generate SQL offline for this question. Configure an LLM "
            "API key (LLM_PROVIDER + key) to handle arbitrary questions.",
            detail={"question": question},
        )
    return {"sql": sql, "method": "template:offline"}


# --------------------------------------------------------------------------
# Offline deterministic template engine (covers core finance patterns)
# --------------------------------------------------------------------------
def _amount_threshold(q: str) -> float | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(lakh|lakhs|lac|crore|cr)?", q)
    if not m:
        return None
    val = float(m.group(1))
    unit = (m.group(2) or "").lower()
    if unit in ("lakh", "lakhs", "lac"):
        val *= 100_000
    elif unit in ("crore", "cr"):
        val *= 10_000_000
    return val


def _date_filter(q: str, col: str, dialect: str) -> str:
    if "last quarter" in q:
        if dialect == "postgresql":
            return f"{col} >= date_trunc('quarter', CURRENT_DATE) - interval '3 months' AND {col} < date_trunc('quarter', CURRENT_DATE)"
        return (f"{col} >= date(date(CURRENT_DATE,'start of month'), '-' || ((CAST(strftime('%m',CURRENT_DATE) AS INT)-1)%3+3) || ' months') "
                f"AND {col} < date(CURRENT_DATE,'start of month','-' || ((CAST(strftime('%m',CURRENT_DATE) AS INT)-1)%3) || ' months')")
    if "this month" in q:
        if dialect == "postgresql":
            return f"date_trunc('month', {col}) = date_trunc('month', CURRENT_DATE)"
        return f"strftime('%Y-%m', {col}) = strftime('%Y-%m', CURRENT_DATE)"
    if "last month" in q:
        if dialect == "postgresql":
            return f"date_trunc('month', {col}) = date_trunc('month', CURRENT_DATE) - interval '1 month'"
        return f"strftime('%Y-%m', {col}) = strftime('%Y-%m', date(CURRENT_DATE,'-1 month'))"
    return ""


def _template_generate(question: str) -> str | None:
    q = question.lower()
    dialect = _dialect()
    limit = settings.max_rows_returned

    # Pattern 1: unpaid invoices above <amount> [time]
    if "invoice" in q and ("unpaid" in q or "outstanding" in q or "overdue" in q):
        conds = ["i.status != 'paid'"] if "overdue" in q else ["i.status = 'unpaid'"]
        thr = _amount_threshold(q)
        if thr and ("above" in q or "over" in q or "greater" in q or ">" in q or "more than" in q):
            conds.append(f"i.amount > {thr:.0f}")
        df = _date_filter(q, "i.invoice_date", dialect)
        if df:
            conds.append(df)
        where = " AND ".join(conds)
        return (f"SELECT i.invoice_number, v.vendor_name, i.amount, i.status, "
                f"i.invoice_date, i.due_date "
                f"FROM invoices i JOIN vendors v ON i.vendor_id = v.vendor_id "
                f"WHERE {where} ORDER BY i.amount DESC LIMIT {min(limit, 100)}")

    # Pattern 2: top N vendors by payment delay
    if "vendor" in q and ("delay" in q or "late" in q):
        n = 10
        m = re.search(r"top\s+(\d+)", q)
        if m:
            n = int(m.group(1))
        delay_expr = ("AVG(EXTRACT(DAY FROM (p.payment_date - i.due_date)))"
                      if dialect == "postgresql"
                      else "AVG(julianday(p.payment_date) - julianday(i.due_date))")
        return (f"SELECT v.vendor_name, ROUND({delay_expr}, 1) AS avg_delay_days, "
                f"COUNT(*) AS payments_count "
                f"FROM payments p JOIN invoices i ON p.invoice_id = i.invoice_id "
                f"JOIN vendors v ON i.vendor_id = v.vendor_id "
                f"GROUP BY v.vendor_name HAVING COUNT(*) > 0 "
                f"ORDER BY avg_delay_days DESC LIMIT {n}")

    # Pattern 3: customers with highest outstanding balance [time]
    if "customer" in q and ("outstanding" in q or "balance" in q):
        df = _date_filter(q, "o.order_date", dialect)
        where = f"WHERE {df} " if df else ""
        return (f"SELECT c.customer_name, c.segment, "
                f"SUM(o.order_value - o.amount_received) AS outstanding_balance "
                f"FROM sales_orders o JOIN customers c ON o.customer_id = c.customer_id "
                f"{where}GROUP BY c.customer_name, c.segment "
                f"HAVING SUM(o.order_value - o.amount_received) > 0 "
                f"ORDER BY outstanding_balance DESC LIMIT {min(limit, 50)}")

    # Pattern 4: total / count of invoices
    if "invoice" in q and ("total" in q or "sum" in q or "how many" in q or "count" in q):
        agg = "COUNT(*) AS invoice_count" if ("how many" in q or "count" in q) else "SUM(amount) AS total_amount"
        df = _date_filter(q, "invoice_date", dialect)
        where = f" WHERE {df}" if df else ""
        return f"SELECT {agg} FROM invoices{where}"

    return None

