"""Turn raw result rows into a business-friendly summary + plain-English
explanation of the SQL (query explanation engine)."""
from __future__ import annotations

import re




def _humanize_col(col: str) -> str:
    return col.replace("_", " ").title()


def summarize(question: str, sql: str, result: dict) -> str:
    rows = result["rows"]
    n = result["row_count"]
    if n == 0:
        return "No records matched your question."

    # single scalar answer
    if n == 1 and len(result["columns"]) == 1:
        col = result["columns"][0]
        val = rows[0][col]
        return f"{_humanize_col(col)}: {_fmt(val)}."

    # ranked list -> describe the leader
    lead = rows[0]
    cols = result["columns"]
    label_col = next((c for c in cols if isinstance(lead[c], str)), cols[0])
    metric_col = next((c for c in cols if isinstance(lead[c], (int, float))), None)
    head = f"Found {n} result{'s' if n != 1 else ''}."
    if metric_col is not None:
        head += (f" Top: {lead[label_col]} with "
                 f"{_humanize_col(metric_col)} = {_fmt(lead[metric_col])}.")
    return head


def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:,.2f}"
    if isinstance(v, int):
        return f"{v:,}"
    return str(v)


def explain(sql: str) -> str:
    """Plain-English explanation of what the SQL does using local parsing."""
    return _rule_explain(sql)


def _rule_explain(sql: str) -> str:
    s = sql.lower()
    parts: list[str] = []
    tables = re.findall(r"\b(?:from|join)\s+([a-z_]\w*)", s)
    if tables:
        parts.append("Reads from " + ", ".join(dict.fromkeys(tables)) + ".")
    if "where" in s:
        parts.append("Filters rows by the stated conditions.")
    if "group by" in s:
        parts.append("Aggregates results by group.")
    if "order by" in s:
        direction = "highest first" if "desc" in s else "ascending"
        parts.append(f"Sorts {direction}.")
    m = re.search(r"limit\s+(\d+)", s)
    if m:
        parts.append(f"Returns up to {m.group(1)} rows.")
    return " ".join(parts) or "Selects matching records."

