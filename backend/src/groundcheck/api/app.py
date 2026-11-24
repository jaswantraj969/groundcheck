"""FastAPI application (P4 minimal version: ask over one workspace; auth and tenants come in P7).

Models load lazily on first use and stay loaded, so the API starts without them and health
checks do not depend on Ollama.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from groundcheck.config import get_settings
from groundcheck.db.models import Tenant
from groundcheck.db.session import session_scope
from groundcheck.generation.ollama import OllamaGenerator
from groundcheck.models import registry
from groundcheck.models.onnx import CrossEncoder, Embedder
from groundcheck.pipeline import Policy, answer
from groundcheck.retrieval.hybrid import HybridRetriever
from groundcheck.verify.nli import NliVerifier

app = FastAPI(title="GroundCheck", version="0.1.0")


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    workspace: str = Field(default="demo", max_length=200)


@lru_cache
def components() -> tuple[HybridRetriever, OllamaGenerator, NliVerifier]:
    settings = get_settings()
    retriever = HybridRetriever(
        Embedder(registry.ensure(settings.embedding_model)),
        CrossEncoder(registry.ensure(settings.reranker_model)),
    )
    generator = OllamaGenerator(settings.ollama_url, "llama3.2:3b")
    return retriever, generator, NliVerifier()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/ask")
def ask(request: AskRequest) -> dict[str, Any]:
    retriever, generator, verifier = components()
    with session_scope() as session:
        tenant = session.scalar(select(Tenant).where(Tenant.name == request.workspace))
        if tenant is None:
            raise HTTPException(status_code=404, detail="workspace not found")
        result = answer(
            session, tenant.id, request.question, retriever, generator, verifier, Policy()
        )
    return result.as_dict()
