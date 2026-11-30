"""Engines and session scopes.

- `session_scope()` uses the owner connection (migrations, command-line tools, evaluation).
- `tenant_scope(tenant_id)` uses the application role and sets app.tenant_id for the
  transaction, so row-level security limits every statement to that tenant.
- `anonymous_scope()` uses the application role with no tenant: it sees no tenant rows, and can
  only call the login and session lookup functions.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from groundcheck.config import get_settings


@lru_cache
def engine(url: str | None = None) -> Engine:
    return create_engine(url or get_settings().database_url, pool_pre_ping=True)


def app_engine() -> Engine:
    return engine(get_settings().app_database_url)


@contextmanager
def _scope(bind: Engine, tenant_id: uuid.UUID | None) -> Iterator[Session]:
    factory = sessionmaker(bind=bind, expire_on_commit=False)
    session = factory()
    try:
        if tenant_id is not None:
            session.execute(
                text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant_id)}
            )
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()


@contextmanager
def session_scope(url: str | None = None) -> Iterator[Session]:
    with _scope(engine(url), None) as session:
        yield session


@contextmanager
def tenant_scope(tenant_id: uuid.UUID) -> Iterator[Session]:
    with _scope(app_engine(), tenant_id) as session:
        yield session


@contextmanager
def anonymous_scope() -> Iterator[Session]:
    with _scope(app_engine(), None) as session:
        yield session
