"""Ingestion jobs (RQ worker). Start with: python -m groundcheck.worker

An upload creates a document row with status "queued" and enqueues `ingest_document` with the
bytes. The job parses the bytes (type decided by content), chunks, embeds and stores them inside
the uploading tenant's scope, and sets the status to "ready", or "failed" with the reason.
"""

from __future__ import annotations

import sys
import uuid
from functools import lru_cache

from groundcheck.config import get_settings
from groundcheck.db.models import Document
from groundcheck.db.session import tenant_scope
from groundcheck.ingest.parsers import UnsupportedDocument, parse
from groundcheck.ingest.service import add_chunks
from groundcheck.models.onnx import Embedder, TextEmbedder

QUEUE = "ingest"


@lru_cache
def embedder() -> TextEmbedder:
    from groundcheck.models import registry

    return Embedder(registry.ensure(get_settings().embedding_model))


def ingest_document(
    tenant_id: str,
    document_id: str,
    filename: str,
    data: bytes,
    text_embedder: TextEmbedder | None = None,
) -> int:
    """Returns the number of chunks stored (0 when the document failed)."""
    tenant, doc_id = uuid.UUID(tenant_id), uuid.UUID(document_id)
    with tenant_scope(tenant) as session:
        document = session.get(Document, doc_id)
        if document is None or document.tenant_id != tenant:
            return 0
        document.status = "processing"
    try:
        parsed = parse(data, filename)
        if not parsed.sections:
            raise UnsupportedDocument("no text found")
        with tenant_scope(tenant) as session:
            document = session.get(Document, doc_id)
            if document is None:
                return 0
            count = add_chunks(
                session,
                document,
                parsed.sections,
                text_embedder or embedder(),
                get_settings().chunk_max_words,
            )
            document.status = "ready"
            document.media_type = parsed.media_type
            if parsed.pages_without_text:
                document.error = (
                    f"pages without a text layer (not OCR'd): {parsed.pages_without_text}"
                )
        return count
    except Exception as exc:
        with tenant_scope(tenant) as session:
            document = session.get(Document, doc_id)
            if document is not None:
                document.status = "failed"
                document.error = f"{type(exc).__name__}: {exc}"[:500]
        return 0


def main() -> int:
    from redis import Redis
    from rq import Queue, Worker

    connection = Redis.from_url(get_settings().redis_url)
    Worker([Queue(QUEUE, connection=connection)], connection=connection).work()
    return 0


if __name__ == "__main__":
    sys.exit(main())
