"""Create & populate the materialized finance tables with realistic data.

Generates vendors, customers, invoices, payments and sales_orders spanning the
last ~12 months so demo questions (last quarter, this month, overdue, etc.)
return meaningful rows.

Run:  python -m app.db.seed
"""
from __future__ import annotations

import random
from datetime import date, timedelta

from sqlalchemy import text

from app.config import settings
from app.core.logging_config import configure_logging, get_logger
from app.db.session import engine

random.seed(7)
log = get_logger(__name__)

TODAY = date.today()

DDL = [
    "DROP TABLE IF EXISTS payments",
    "DROP TABLE IF EXISTS invoices",
    "DROP TABLE IF EXISTS sales_orders",
    "DROP TABLE IF EXISTS vendors",
    "DROP TABLE IF EXISTS customers",
    """CREATE TABLE vendors (
        vendor_id INTEGER PRIMARY KEY,
        vendor_name TEXT NOT NULL,
        category TEXT,
        payment_terms_days INTEGER,
        country TEXT,
        onboarded_on DATE
    )""",
    """CREATE TABLE customers (
        customer_id INTEGER PRIMARY KEY,
        customer_name TEXT NOT NULL,
        segment TEXT,
        region TEXT,
        credit_limit NUMERIC,
        created_on DATE
    )""",
    """CREATE TABLE invoices (
        invoice_id INTEGER PRIMARY KEY,
        vendor_id INTEGER REFERENCES vendors(vendor_id),
        invoice_number TEXT,
        amount NUMERIC,
        tax_amount NUMERIC,
        status TEXT,
        invoice_date DATE,
        due_date DATE
    )""",
    """CREATE TABLE payments (
        payment_id INTEGER PRIMARY KEY,
        invoice_id INTEGER REFERENCES invoices(invoice_id),
        paid_amount NUMERIC,
        payment_date DATE,
        method TEXT
    )""",
    """CREATE TABLE sales_orders (
        order_id INTEGER PRIMARY KEY,
        customer_id INTEGER REFERENCES customers(customer_id),
        order_value NUMERIC,
        amount_received NUMERIC,
        status TEXT,
        order_date DATE,
        due_date DATE
    )""",
]

VENDOR_NAMES = ["Apex Logistics", "BlueChip IT", "Crescent Steel", "Delta Packaging",
                "Everest Cloud", "Falcon Freight", "Ganges Chemicals", "Horizon Media",
                "Indus Power", "Jupiter Components", "Kaveri Textiles", "Lotus Pharma"]
CUSTOMER_NAMES = ["Northwind Corp", "Sterling Retail", "Vertex Health", "Quantum Bank",
                  "Maple Foods", "Orbit Telecom", "Pinnacle Auto", "Riverside Edu",
                  "Summit Energy", "Tradewind Exports"]
CATEGORIES = ["IT", "Logistics", "Raw Material", "Marketing", "Utilities"]
SEGMENTS = ["Enterprise", "Mid-Market", "SMB"]
REGIONS = ["North", "South", "East", "West"]
METHODS = ["NEFT", "RTGS", "Cheque", "UPI"]


def _rand_date(days_back_min: int, days_back_max: int) -> date:
    return TODAY - timedelta(days=random.randint(days_back_min, days_back_max))


def seed() -> None:
    configure_logging()
    with engine.begin() as conn:
        for stmt in DDL:
            conn.execute(text(stmt))

        # vendors
        for vid, name in enumerate(VENDOR_NAMES, start=1):
            conn.execute(text(
                "INSERT INTO vendors VALUES (:i,:n,:c,:t,:co,:o)"),
                {"i": vid, "n": name, "c": random.choice(CATEGORIES),
                 "t": random.choice([15, 30, 45, 60]), "co": "India",
                 "o": _rand_date(400, 1200).isoformat()})

        # customers
        for cid, name in enumerate(CUSTOMER_NAMES, start=1):
            conn.execute(text(
                "INSERT INTO customers VALUES (:i,:n,:s,:r,:cl,:c)"),
                {"i": cid, "n": name, "s": random.choice(SEGMENTS),
                 "r": random.choice(REGIONS), "cl": random.choice([2_000_000, 5_000_000, 10_000_000]),
                 "c": _rand_date(200, 1000).isoformat()})

        # invoices + payments
        pay_id = 1
        for inv_id in range(1, 401):
            vid = random.randint(1, len(VENDOR_NAMES))
            inv_date = _rand_date(5, 360)
            terms = random.choice([15, 30, 45, 60])
            due = inv_date + timedelta(days=terms)
            amount = round(random.choice([
                random.uniform(50_000, 400_000),       # small
                random.uniform(400_000, 1_500_000),     # medium / >5L
                random.uniform(1_500_000, 6_000_000),   # large
            ]), 2)
            status = random.choices(["paid", "unpaid", "partially_paid"], weights=[0.5, 0.35, 0.15])[0]
            conn.execute(text(
                "INSERT INTO invoices VALUES (:i,:v,:num,:a,:tax,:s,:d,:due)"),
                {"i": inv_id, "v": vid, "num": f"INV-{inv_id:05d}", "a": amount,
                 "tax": round(amount * 0.18, 2), "s": status,
                 "d": inv_date.isoformat(), "due": due.isoformat()})

            if status in ("paid", "partially_paid"):
                # some payments are late -> drives "payment delays" analysis
                delay = random.choice([-3, 0, 2, 7, 15, 30, 45])
                pay_date = due + timedelta(days=delay)
                if pay_date > TODAY:
                    pay_date = TODAY
                paid = amount if status == "paid" else round(amount * random.uniform(0.3, 0.7), 2)
                conn.execute(text(
                    "INSERT INTO payments VALUES (:i,:inv,:p,:d,:m)"),
                    {"i": pay_id, "inv": inv_id, "p": paid,
                     "d": pay_date.isoformat(), "m": random.choice(METHODS)})
                pay_id += 1

        # sales orders
        for oid in range(1, 301):
            cid = random.randint(1, len(CUSTOMER_NAMES))
            odate = _rand_date(5, 360)
            due = odate + timedelta(days=random.choice([30, 45, 60]))
            value = round(random.uniform(100_000, 8_000_000), 2)
            received = round(value * random.choice([0.0, 0.4, 0.7, 1.0]), 2)
            status = "closed" if received >= value else ("overdue" if due < TODAY else "open")
            conn.execute(text(
                "INSERT INTO sales_orders VALUES (:i,:c,:v,:r,:s,:d,:due)"),
                {"i": oid, "c": cid, "v": value, "r": received, "s": status,
                 "d": odate.isoformat(), "due": due.isoformat()})

    log.info("Seed complete: 12 vendors, 10 customers, 400 invoices, ~300 payments, 300 orders.")


if __name__ == "__main__":
    seed()
