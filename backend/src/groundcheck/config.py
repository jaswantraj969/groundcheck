"""Application settings, read from the environment (prefix GROUNDCHECK_)."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GROUNDCHECK_", env_file=None)

    database_url: str = "postgresql+psycopg://groundcheck:groundcheck@127.0.0.1:5433/groundcheck"
    redis_url: str = "redis://127.0.0.1:6380/0"
    ollama_url: str = "http://127.0.0.1:11434"
    embedding_model: str = "bge-small-en-v1.5"
    reranker_model: str = "ms-marco-MiniLM-L6-v2"
    chunk_max_words: int = 200


@lru_cache
def get_settings() -> Settings:
    return Settings()
