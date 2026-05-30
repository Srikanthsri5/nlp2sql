"""Generate a realistic enterprise schema catalog of 800+ tables.

Most tables are *metadata-only* (used to stress-test schema retrieval at scale).
A core set of finance tables is flagged ``materialized: true`` and is actually
created + populated in SQLite/Postgres so that generated SQL really executes.

Run:  python -m scripts.generate_schema_catalog
"""
from __future__ import annotations

import json
import os
import random

random.seed(42)

OUT = os.environ.get("SCHEMA_CATALOG_PATH", "./data/schema_catalog.json")

# --------------------------------------------------------------------------
# 1) Core materialized finance tables (real data lives here)
# --------------------------------------------------------------------------
CORE_TABLES: list[dict] = [
    {
        "name": "vendors",
        "domain": "accounts_payable",
        "description": "Master list of vendors / suppliers the company purchases from. "
                       "Holds vendor name, category, payment terms and onboarding date.",
        "materialized": True,
        "columns": [
            {"name": "vendor_id", "type": "INTEGER", "pk": True, "description": "Primary key"},
            {"name": "vendor_name", "type": "TEXT", "description": "Legal name of the vendor"},
            {"name": "category", "type": "TEXT", "description": "Spend category, e.g. IT, Logistics, Raw Material"},
            {"name": "payment_terms_days", "type": "INTEGER", "description": "Agreed net payment terms in days"},
            {"name": "country", "type": "TEXT", "description": "Vendor country"},
            {"name": "onboarded_on", "type": "DATE", "description": "Date vendor was onboarded"},
        ],
        "relationships": [{"column": "vendor_id", "references": "invoices.vendor_id"}],
    },
    {
        "name": "customers",
        "domain": "accounts_receivable",
        "description": "Master list of customers the company sells to, with segment, "
                       "credit limit and region. Used for receivables and outstanding balances.",
        "materialized": True,
        "columns": [
            {"name": "customer_id", "type": "INTEGER", "pk": True, "description": "Primary key"},
            {"name": "customer_name", "type": "TEXT", "description": "Customer legal/display name"},
            {"name": "segment", "type": "TEXT", "description": "Enterprise / Mid-Market / SMB"},
            {"name": "region", "type": "TEXT", "description": "Sales region"},
            {"name": "credit_limit", "type": "NUMERIC", "description": "Approved credit limit"},
            {"name": "created_on", "type": "DATE", "description": "Customer creation date"},
        ],
        "relationships": [{"column": "customer_id", "references": "sales_orders.customer_id"}],
    },
    {
        "name": "invoices",
        "domain": "accounts_payable",
        "description": "Vendor invoices (accounts payable). Each invoice has an amount, "
                       "invoice date, due date, status (paid/unpaid/partially_paid) and the "
                       "vendor it belongs to. Core table for unpaid / overdue analysis.",
        "materialized": True,
        "columns": [
            {"name": "invoice_id", "type": "INTEGER", "pk": True, "description": "Primary key"},
            {"name": "vendor_id", "type": "INTEGER", "fk": "vendors.vendor_id", "description": "Vendor that issued the invoice"},
            {"name": "invoice_number", "type": "TEXT", "description": "Human-readable invoice number"},
            {"name": "amount", "type": "NUMERIC", "description": "Invoice gross amount in INR"},
            {"name": "tax_amount", "type": "NUMERIC", "description": "Tax component"},
            {"name": "status", "type": "TEXT", "description": "paid | unpaid | partially_paid"},
            {"name": "invoice_date", "type": "DATE", "description": "Date the invoice was raised"},
            {"name": "due_date", "type": "DATE", "description": "Date payment is due"},
        ],
        "relationships": [
            {"column": "vendor_id", "references": "vendors.vendor_id"},
            {"column": "invoice_id", "references": "payments.invoice_id"},
        ],
    },
    {
        "name": "payments",
        "domain": "accounts_payable",
        "description": "Payments made against vendor invoices. Captures paid amount, "
                       "payment date and method. Used to measure payment delays vs due date.",
        "materialized": True,
        "columns": [
            {"name": "payment_id", "type": "INTEGER", "pk": True, "description": "Primary key"},
            {"name": "invoice_id", "type": "INTEGER", "fk": "invoices.invoice_id", "description": "Invoice being paid"},
            {"name": "paid_amount", "type": "NUMERIC", "description": "Amount paid"},
            {"name": "payment_date", "type": "DATE", "description": "Date payment was made"},
            {"name": "method", "type": "TEXT", "description": "NEFT | RTGS | Cheque | UPI"},
        ],
        "relationships": [{"column": "invoice_id", "references": "invoices.invoice_id"}],
    },
    {
        "name": "sales_orders",
        "domain": "accounts_receivable",
        "description": "Customer sales orders with order value, status and dates. "
                       "Drives receivables and outstanding balance calculations.",
        "materialized": True,
        "columns": [
            {"name": "order_id", "type": "INTEGER", "pk": True, "description": "Primary key"},
            {"name": "customer_id", "type": "INTEGER", "fk": "customers.customer_id", "description": "Ordering customer"},
            {"name": "order_value", "type": "NUMERIC", "description": "Total order value in INR"},
            {"name": "amount_received", "type": "NUMERIC", "description": "Amount already collected"},
            {"name": "status", "type": "TEXT", "description": "open | closed | overdue"},
            {"name": "order_date", "type": "DATE", "description": "Date order was placed"},
            {"name": "due_date", "type": "DATE", "description": "Payment due date"},
        ],
        "relationships": [{"column": "customer_id", "references": "customers.customer_id"}],
    },
]

# --------------------------------------------------------------------------
# 2) Synthetic metadata-only tables to reach 800+ (retrieval at scale)
# --------------------------------------------------------------------------
DOMAINS = {
    "general_ledger": ["journal", "ledger", "account", "trial_balance", "cost_center", "fiscal_period"],
    "procurement": ["purchase_order", "requisition", "goods_receipt", "rfq", "contract", "approval"],
    "inventory": ["item", "stock", "warehouse", "batch", "movement", "reorder", "valuation"],
    "hr": ["employee", "payroll", "attendance", "leave", "appraisal", "department", "designation"],
    "crm": ["lead", "opportunity", "campaign", "activity", "ticket", "contact"],
    "logistics": ["shipment", "carrier", "route", "delivery", "tracking", "freight"],
    "manufacturing": ["work_order", "bom", "machine", "production_run", "quality_check", "downtime"],
    "treasury": ["bank_account", "cashflow", "forex", "loan", "investment", "reconciliation"],
    "tax": ["gst_return", "tds", "tax_code", "filing", "assessment"],
    "assets": ["fixed_asset", "depreciation", "maintenance", "disposal", "lease"],
    "compliance": ["audit_log", "policy", "incident", "risk", "control"],
    "marketing": ["channel", "spend", "attribution", "segment", "email_campaign"],
}
COL_TEMPLATES = [
    ("id", "INTEGER"), ("code", "TEXT"), ("name", "TEXT"), ("status", "TEXT"),
    ("amount", "NUMERIC"), ("quantity", "INTEGER"), ("created_on", "DATE"),
    ("updated_on", "DATE"), ("ref_id", "INTEGER"), ("notes", "TEXT"),
]


def _make_synthetic(target_total: int) -> list[dict]:
    tables: list[dict] = []
    i = 0
    while len(tables) + len(CORE_TABLES) < target_total:
        domain = random.choice(list(DOMAINS))
        base = random.choice(DOMAINS[domain])
        suffix = random.choice(["", "_history", "_summary", "_detail", "_audit", "_staging", "_archive", "_v2"])
        name = f"{domain[:3]}_{base}{suffix}_{i}"
        ncols = random.randint(5, 11)
        cols = [{"name": f"{base}_id", "type": "INTEGER", "pk": True, "description": "Primary key"}]
        for cn, ct in random.sample(COL_TEMPLATES, k=ncols - 1):
            cols.append({"name": f"{base}_{cn}", "type": ct, "description": f"{base} {cn}"})
        tables.append({
            "name": name,
            "domain": domain,
            "description": f"{domain.replace('_', ' ').title()} table for {base.replace('_', ' ')} "
                           f"records. Stores {base} transactions and related attributes.",
            "materialized": False,
            "columns": cols,
            "relationships": [],
        })
        i += 1
    return tables


def build_catalog(total: int = 820) -> dict:
    tables = CORE_TABLES + _make_synthetic(total)
    return {"version": 1, "table_count": len(tables), "tables": tables}


def main() -> None:
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    catalog = build_catalog()
    with open(OUT, "w") as f:
        json.dump(catalog, f, indent=2)
    print(f"Wrote {catalog['table_count']} tables to {OUT} "
          f"({sum(t['materialized'] for t in catalog['tables'])} materialized).")


if __name__ == "__main__":
    main()
