import uuid

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from groundcheck.db.models import Chunk, Tenant
from groundcheck.ingest.chunking import Section
from groundcheck.ingest.service import ingest_bytes, ingest_sections
from groundcheck.retrieval.hybrid import HybridRetriever

pytestmark = pytest.mark.integration


def make_tenant(session: Session, name: str) -> uuid.UUID:
    tenant = Tenant(id=uuid.uuid4(), name=f"{name}-{uuid.uuid4().hex[:6]}", alpha=0.1)
    session.add(tenant)
    session.flush()
    return tenant.id


def test_hybrid_finds_the_relevant_chunk(pg_engine: Engine, fake_embedder) -> None:  # type: ignore[no-untyped-def]
    with Session(pg_engine) as session:
        tenant = make_tenant(session, "a")
        sections = [
            Section("The Eiffel Tower is in Paris and was completed in 1889."),
            Section("Photosynthesis converts light energy into chemical energy in plants."),
            Section("The Danube flows through Vienna, Budapest and Belgrade."),
        ]
        ingest_sections(
            session, tenant, "facts", sections, sha256="s1", media_type="text/plain",
            size=1, embedder=fake_embedder,
        )  # fmt: skip
        session.commit()
        retriever = HybridRetriever(fake_embedder)
        top = retriever.retrieve(session, tenant, "When was the Eiffel Tower completed?", top_k=3)
        assert "Eiffel" in top[0].text
        assert top[0].scores["lexical"] > 0
        # Ingesting the same bytes again is a no-op.
        again = ingest_sections(
            session, tenant, "facts", sections, sha256="s1", media_type="text/plain",
            size=1, embedder=fake_embedder,
        )  # fmt: skip
        session.commit()
        count = session.scalar(select(func.count()).where(Chunk.document_id == again.id))
        assert count == 3


def test_retrieval_never_returns_another_tenants_chunks(pg_engine: Engine, fake_embedder) -> None:  # type: ignore[no-untyped-def]
    with Session(pg_engine) as session:
        alice = make_tenant(session, "alice")
        bob = make_tenant(session, "bob")
        ingest_bytes(
            session, alice, "a", b"Alice secret: the launch code is 4471.", "a.txt", fake_embedder
        )
        ingest_bytes(
            session, bob, "b", b"Bob notes about gardening and tomatoes.", "b.txt", fake_embedder
        )
        session.commit()
        retriever = HybridRetriever(fake_embedder)
        results = retriever.retrieve(session, bob, "What is the launch code?", top_k=10)
        alice_docs = {
            row.document_id
            for row in session.execute(select(Chunk).where(Chunk.tenant_id == alice)).scalars()
        }
        assert results, "bob's own chunk should still be returned by the dense ranker"
        assert all(r.document_id not in alice_docs for r in results)
        assert all("4471" not in r.text for r in results)
