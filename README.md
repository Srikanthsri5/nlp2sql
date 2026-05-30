# Enterprise AI Data Assistant — NLP-to-SQL

Ask business questions in plain English, get back SQL and real results.

> *"Show unpaid invoices above 5 lakhs from last quarter"*
> → SQL generated → executed → business-friendly answer

Works **offline with zero API keys** using built-in templates. Plug in a Gemini key for arbitrary questions.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| API Framework | FastAPI |
| Database | SQLite (PostgreSQL-ready) |
| Vector Search | FAISS |
| Embeddings | TF-IDF fallback (sentence-transformers optional) |
| LLM | Google Gemini 1.5 Flash 8B |
| Config | pydantic-settings + `.env` |
| Tests | pytest + httpx |

---

## Quick Start

```bash
# 1. Create virtual environment and install dependencies
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt

# 2. Copy config and set your Gemini key
cp .env.example .env
# Edit .env → set GEMINI_API_KEY=AIza...  and  LLM_PROVIDER=gemini

# 3. Generate the 820-table schema catalog and seed demo data
python -m scripts.generate_schema_catalog
python -m app.db.seed

# 4. Start the server
uvicorn app.main:app --reload
```

Open **http://localhost:8000/docs** for interactive Swagger UI.

---

## Configuration (`.env`)

```env
LLM_PROVIDER=gemini                    # gemini | offline
GEMINI_API_KEY=AIza...                 # from https://aistudio.google.com/apikey
GEMINI_MODEL=gemini-1.5-flash-8b
DATABASE_URL=sqlite:///./data/enterprise.db
TOP_K_TABLES=8
MAX_ROWS_RETURNED=500
```

No key? Set `LLM_PROVIDER=offline` — pre-built templates still handle common queries.

---

## Sample Queries

All queries go to `POST /api/v1/query` with body `{ "question": "..." }`.

### Offline (template) — works without any API key

```json
{ "question": "Show unpaid invoices above 5 lakhs from last quarter" }
```

### With Gemini — arbitrary natural language

```json
{ "question": "Show all vendors sorted by onboarding date" }
```
```json
{ "question": "Which customers have pending orders?" }
```
```json
{ "question": "Total payments received per vendor this year" }
```
```json
{ "question": "Top 5 customers by sales order value" }
```

### Sample Response

```json
{
  "question": "Show unpaid invoices above 5 lakhs from last quarter",
  "sql": "SELECT i.invoice_number, v.vendor_name, i.amount, i.status, i.due_date FROM invoices i JOIN vendors v ON i.vendor_id = v.vendor_id WHERE i.status = 'unpaid' AND i.amount > 500000 ORDER BY i.amount DESC LIMIT 100",
  "summary": "Found 19 results. Top: INV-00136 with Amount = 5,973,276.07.",
  "explanation": "Reads from invoices and vendors. Filters by unpaid status and amount > 500,000. Sorts highest first.",
  "result": {
    "columns": ["invoice_number", "vendor_name", "amount", "status", "due_date"],
    "rows": [["INV-00136", "Jupiter Components", 5973276.07, "unpaid", "2026-04-11"]]
  }
}
```

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/v1/health` | Server health, DB status, LLM backend |
| `POST` | `/api/v1/query` | Natural language → SQL → results |
| `POST` | `/api/v1/retrieve` | See which tables the retriever picks |
| `GET` | `/api/v1/schema/{table}` | Metadata for a specific table |

---

## Project Layout

```
nlp2sql/
├── app/
│   ├── main.py                 # FastAPI app + middleware
│   ├── config.py               # all settings (env-overridable)
│   ├── api/                    # routes + request/response schemas
│   ├── core/                   # logging, exceptions
│   ├── services/
│   │   ├── pipeline.py         # orchestrates the full request flow
│   │   ├── schema_retriever.py # FAISS vector search over 820 tables
│   │   ├── embeddings.py       # TF-IDF fallback embedder
│   │   ├── sql_generator.py    # Gemini prompt + offline templates
│   │   ├── sql_validator.py    # SELECT-only safety enforcement
│   │   ├── sql_executor.py     # read-only DB execution
│   │   ├── response_builder.py # summary + explanation formatting
│   │   └── llm_client.py       # Gemini / offline abstraction
│   ├── glossary/               # business term mapping
│   └── db/                     # SQLAlchemy session + seed data
├── scripts/
│   └── generate_schema_catalog.py   # builds the 820-table catalog JSON
├── tests/
│   └── test_pipeline.py
├── data/
│   └── schema_catalog.json     # generated — do not edit manually
├── requirements.txt
├── .env.example                # copy to .env and fill in your values
└── postman_collection.json     # ready-to-import API collection
```
