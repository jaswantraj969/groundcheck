"""Shared fixtures. Integration tests need PostgreSQL with pgvector.

GROUNDCHECK_TEST_POSTGRES is a server URL without a database name, for example
postgresql+psycopg://groundcheck:groundcheck@127.0.0.1:5433 . A fresh database is created for
the session, migrated with Alembic, and dropped afterwards. Without the variable, integration
tests are skipped.
"""

from __future__ import annotations

import hashlib
import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import Engine, create_engine, text

BACKEND = Path(__file__).resolve().parents[1]


class FakeEmbedder:
    """Deterministic bag-of-words hashing embedder (384-d), so tests need no model files."""

    dim = 384

    def embed(self, texts: list[str], batch_size: int = 16) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, value in enumerate(texts):
            for word in value.lower().split():
                word = word.strip(".,?!;:'\"()")
                if not word:
                    continue
                slot = int(hashlib.sha256(word.encode()).hexdigest()[:8], 16) % self.dim
                out[row, slot] += 1.0
            norm = np.linalg.norm(out[row])
            out[row] = out[row] / norm if norm else out[row]
            if not norm:
                out[row, 0] = 1.0
        return out

    def embed_queries(self, queries: list[str], batch_size: int = 16) -> np.ndarray:
        return self.embed(queries, batch_size)


@pytest.fixture
def fake_embedder() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture(scope="session")
def pg_url() -> Iterator[str]:
    server = os.environ.get("GROUNDCHECK_TEST_POSTGRES")
    if not server:
        pytest.skip("GROUNDCHECK_TEST_POSTGRES not set")
    name = f"gc_test_{uuid.uuid4().hex[:8]}"
    admin = create_engine(f"{server}/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    url = f"{server}/{name}"
    from alembic import command
    from alembic.config import Config
    from sqlalchemy.engine import make_url

    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    os.environ["GROUNDCHECK_DATABASE_URL"] = url
    # The application role (created by migration 0002), subject to row-level security.
    app_password = os.environ.get("GROUNDCHECK_APP_DB_PASSWORD", "groundcheck_app")
    os.environ["GROUNDCHECK_APP_DATABASE_URL"] = (
        make_url(url)
        .set(username="groundcheck_app", password=app_password)
        .render_as_string(hide_password=False)
    )
    from groundcheck.config import get_settings

    get_settings.cache_clear()
    command.upgrade(config, "head")
    try:
        yield url
    finally:
        from groundcheck.db.session import engine

        engine.cache_clear()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture
def pg_engine(pg_url: str) -> Engine:
    return create_engine(pg_url)
