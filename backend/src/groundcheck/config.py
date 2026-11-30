"""Application settings, read from the environment (prefix GROUNDCHECK_)."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GROUNDCHECK_", env_file=None)

    # Owner connection: migrations, the command-line tools and the evaluation runners.
    database_url: str = "postgresql+psycopg://groundcheck:groundcheck@127.0.0.1:5433/groundcheck"
    # Application connection: role groundcheck_app, subject to row-level security.
    app_database_url: str = (
        "postgresql+psycopg://groundcheck_app:groundcheck_app@127.0.0.1:5433/groundcheck"
    )
    # Empty: rate limits are kept in memory (single process only).
    redis_url: str = "redis://127.0.0.1:6380/0"
    ollama_url: str = "http://127.0.0.1:11434"
    generator_model: str = "llama3.2:3b"
    embedding_model: str = "bge-small-en-v1.5"
    reranker_model: str = "ms-marco-MiniLM-L6-v2"
    # Claim labels ("found in source" / "not found in source"): V3-17m, V1 or none (ADR-0014).
    label_verifier: str = "V3-17m"
    chunk_max_words: int = 200

    session_hours: int = 12
    max_upload_bytes: int = 10 * 1024 * 1024
    max_question_chars: int = 1000
    # Fixed-window rate limits: requests per window.
    login_limit: int = 10
    login_window_seconds: int = 900
    ask_limit: int = 30
    ask_window_seconds: int = 60
    # Take the client address from X-Forwarded-For (only behind the bundled reverse proxy).
    trust_proxy: bool = False
    # Ingest uploads in the RQ worker (true) or in the request (false: tests, single process).
    ingest_in_worker: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
