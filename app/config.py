"""Central configuration. All values overridable via environment / .env.

Why two files?
  .env        → the actual values (API keys, URLs, secrets). Owned by deployment/ops.
  config.py   → the schema (what settings exist, their types, defaults, validation).
                Any module just does `from app.config import settings` and gets a
                fully-typed, validated object — no scattered os.getenv() calls.
"""
from __future__ import annotations

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        env_ignore_empty=True,
    )

    # --- App ---
    app_name: str = "Enterprise AI Data Assistant (NLP-to-SQL)"
    environment: str = "development"
    log_level: str = "INFO"

    # --- Database ---
    # Defaults to a zero-config local SQLite file so the project runs out of the box.
    # For PostgreSQL set:  DATABASE_URL=postgresql+psycopg2://user:pass@host:5432/db
    database_url: str = "sqlite:///./data/enterprise.db"

    # --- LLM provider: "gemini" | "offline" ---
    llm_provider: str = "offline"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-1.5-flash-8b"
    llm_temperature: float = 0.0

    # --- Embeddings ---
    embedding_model: str = "all-MiniLM-L6-v2"
    embedding_dim: int = 384          # used by the fallback hashing embedder
    use_sentence_transformers: bool = True

    # --- Retrieval ---
    top_k_tables: int = 8             # tables surfaced to the SQL generator
    retrieval_min_score: float = 0.15

    # --- Safety / execution ---
    max_rows_returned: int = 500
    query_timeout_seconds: int = 15
    allow_only_select: bool = True

    # --- Schema catalog ---
    schema_catalog_path: str = "./data/schema_catalog.json"
    faiss_index_path: str = "./data/schema.index"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
