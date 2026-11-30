"""Store a parsed document: chunks, embeddings and the full-text vector (computed by Postgres)."""

from __future__ import annotations

import hashlib
import uuid

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from groundcheck.db.models import Chunk, Document
from groundcheck.ingest.chunking import Section, chunk_sections
from groundcheck.ingest.parsers import parse
from groundcheck.models.onnx import TextEmbedder


def ingest_sections(
    session: Session,
    tenant_id: uuid.UUID,
    title: str,
    sections: list[Section],
    *,
    sha256: str,
    media_type: str,
    size: int,
    embedder: TextEmbedder,
    attribution: str = "",
    max_words: int = 200,
) -> Document:
    """Idempotent: a document with the same sha256 in the same tenant is returned unchanged."""
    existing = session.scalar(
        select(Document).where(Document.tenant_id == tenant_id, Document.sha256 == sha256)
    )
    if existing is not None:
        return existing
    document = Document(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        title=title,
        media_type=media_type,
        sha256=sha256,
        bytes=size,
        attribution=attribution,
        status="ready",
    )
    session.add(document)
    session.flush()  # the document row must exist before its chunks (foreign key)
    add_chunks(session, document, sections, embedder, max_words)
    return document


def add_chunks(
    session: Session,
    document: Document,
    sections: list[Section],
    embedder: TextEmbedder,
    max_words: int = 200,
) -> int:
    """Chunk, embed and store the sections of an existing document. Returns the chunk count."""
    tenant_id, sha256 = document.tenant_id, document.sha256
    chunks = chunk_sections(sections, sha256, max_words=max_words)
    vectors: list[np.ndarray] = list(embedder.embed([c.text for c in chunks])) if chunks else []
    for chunk, vector in zip(chunks, vectors, strict=True):
        session.add(
            Chunk(
                tenant_id=tenant_id,
                document_id=document.id,
                chunk_id=chunk.chunk_id,
                ordinal=chunk.ordinal,
                section_title=chunk.section_title,
                page=chunk.page,
                start_char=chunk.start,
                end_char=chunk.end,
                text=chunk.text,
                embedding=np.asarray(vector, dtype=np.float32),
            )
        )
    session.flush()
    return len(chunks)


def ingest_bytes(
    session: Session,
    tenant_id: uuid.UUID,
    title: str,
    data: bytes,
    filename: str,
    embedder: TextEmbedder,
    attribution: str = "",
) -> Document:
    parsed = parse(data, filename)
    return ingest_sections(
        session,
        tenant_id,
        title,
        parsed.sections,
        sha256=hashlib.sha256(data).hexdigest(),
        media_type=parsed.media_type,
        size=len(data),
        embedder=embedder,
        attribution=attribution,
    )
