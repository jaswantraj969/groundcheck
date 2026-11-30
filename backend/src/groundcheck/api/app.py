"""FastAPI application: auth, ask, feedback, admin (documents, settings, traces, audit, users,
evaluation results).

Every route except /health and /auth/login needs a session token (Authorization: Bearer).
Every tenant-owned query runs in `tenant_scope`, so row-level security limits it to the caller's
tenant; queries also filter on tenant_id explicitly. Admin routes need the admin role.
Models load lazily on first use and stay loaded, so the API starts without them and /health does
not depend on Ollama.
"""

import hashlib
import json
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib import resources
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from groundcheck import auth
from groundcheck.config import Settings, get_settings
from groundcheck.db.models import AuditEntry, Chunk, Document, Feedback, Question, Tenant, User
from groundcheck.db.session import anonymous_scope, tenant_scope
from groundcheck.generation.ollama import Generation
from groundcheck.ingest.parsers import UnsupportedDocument, sniff
from groundcheck.models.onnx import TextEmbedder
from groundcheck.pipeline import Generator, Retriever, answer
from groundcheck.policy import operating
from groundcheck.ratelimit import Limiter, make_limiter
from groundcheck.verify.base import Verifier

SUPPORT_NOTE = (
    "Source support is not the same as correctness: on SQuAD 2.0 these checks did not predict "
    "whether an answer was right."
)


@dataclass
class Components:
    retriever: Retriever
    generator: Generator
    verifier: Verifier | None
    embedder: TextEmbedder


class LazyGenerator:
    """Connects to Ollama on first use (and again after a failure), not at start-up."""

    def __init__(self, url: str, model: str) -> None:
        self.url, self.model = url, model
        self.inner: Any = None
        self.lock = threading.Lock()

    def generate(self, question: str, passages: Any) -> Generation:
        with self.lock:
            if self.inner is None:
                from groundcheck.generation.ollama import OllamaGenerator

                self.inner = OllamaGenerator(self.url, self.model)
        result: Generation = self.inner.generate(question, passages)
        return result


def default_components(settings: Settings) -> Components:
    from groundcheck.models import registry
    from groundcheck.models.onnx import CrossEncoder, Embedder
    from groundcheck.retrieval.hybrid import HybridRetriever

    embedder = Embedder(registry.ensure(settings.embedding_model))
    retriever = HybridRetriever(embedder, CrossEncoder(registry.ensure(settings.reranker_model)))
    verifier: Verifier | None = None
    if settings.label_verifier.lower() != "none":
        from groundcheck.verify.factory import make_verifier

        verifier = make_verifier(settings.label_verifier)
    generator = LazyGenerator(settings.ollama_url, settings.generator_model)
    return Components(retriever, generator, verifier, embedder)


def default_enqueue(settings: Settings) -> Callable[[str, str, str, bytes], None]:
    if not settings.ingest_in_worker:
        from groundcheck.worker import ingest_document

        def inline(tenant_id: str, document_id: str, filename: str, data: bytes) -> None:
            ingest_document(tenant_id, document_id, filename, data)

        return inline
    from redis import Redis
    from rq import Queue

    from groundcheck.worker import QUEUE

    queue = Queue(QUEUE, connection=Redis.from_url(settings.redis_url))

    def enqueue(tenant_id: str, document_id: str, filename: str, data: bytes) -> None:
        queue.enqueue(
            "groundcheck.worker.ingest_document", tenant_id, document_id, filename, data,
            job_timeout=1800,
        )  # fmt: skip

    return enqueue


# --- request and response bodies -------------------------------------------------------------


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=200)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)


class FeedbackRequest(BaseModel):
    question_id: uuid.UUID
    rating: Literal["up", "down"]
    comment: str = Field(default="", max_length=1000)


class SettingsRequest(BaseModel):
    operating_point: Literal["0.1", "0.2", "0.5"]


class NewUserRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=auth.MIN_PASSWORD_LENGTH, max_length=200)
    role: Literal["admin", "member"]


# --- application -----------------------------------------------------------------------------


def create_app(
    components: Callable[[], Components] | None = None,
    limiter: Limiter | None = None,
    enqueue: Callable[[str, str, str, bytes], None] | None = None,
) -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="GroundCheck", version="1.0.0", docs_url=None, redoc_url=None)
    state: dict[str, Any] = {"components": None, "enqueue": enqueue}
    lock = threading.Lock()
    rate = limiter or make_limiter(settings.redis_url)

    def get_components() -> Components:
        with lock:
            if state["components"] is None:
                state["components"] = (components or (lambda: default_components(settings)))()
            built: Components = state["components"]
            return built

    def get_enqueue() -> Callable[[str, str, str, bytes], None]:
        with lock:
            if state["enqueue"] is None:
                state["enqueue"] = default_enqueue(settings)
            fn: Callable[[str, str, str, bytes], None] = state["enqueue"]
            return fn

    @app.middleware("http")
    async def security_headers(request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        return response

    def client_ip(request: Request) -> str:
        if settings.trust_proxy:
            forwarded = request.headers.get("x-forwarded-for", "")
            if forwarded:
                return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    def principal(request: Request) -> auth.Principal:
        header = request.headers.get("authorization", "")
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise HTTPException(401, "not signed in", headers={"WWW-Authenticate": "Bearer"})
        with anonymous_scope() as session:
            found = auth.resolve(session, token.strip())
        if found is None:
            raise HTTPException(401, "session expired or invalid")
        return found

    def admin(user: Annotated[auth.Principal, Depends(principal)]) -> auth.Principal:
        if user.role != "admin":
            raise HTTPException(403, "admin role required")
        return user

    User_ = Annotated[auth.Principal, Depends(principal)]
    Admin_ = Annotated[auth.Principal, Depends(admin)]

    def audit(session: Session, user: auth.Principal, action: str, **detail: Any) -> None:
        session.add(
            AuditEntry(
                tenant_id=user.tenant_id,
                user_id=user.user_id,
                action=action,
                detail=detail,
                created_at=datetime.now(UTC),
            )
        )

    def tenant_row(session: Session, user: auth.Principal) -> Tenant:
        row = session.scalar(select(Tenant).where(Tenant.id == user.tenant_id))
        if row is None:
            raise HTTPException(404, "workspace not found")
        return row

    # --- public ------------------------------------------------------------------------------

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/auth/login")
    def login(body: LoginRequest, request: Request) -> dict[str, Any]:
        email = body.email.strip().lower()
        if not (
            rate.hit(f"login-ip:{client_ip(request)}", settings.login_limit,
                     settings.login_window_seconds)
            and rate.hit(f"login-user:{email}", settings.login_limit,
                         settings.login_window_seconds)
        ):  # fmt: skip
            raise HTTPException(429, "too many sign-in attempts; try again later")
        with anonymous_scope() as session:
            found = auth.authenticate(session, email, body.password)
        if found is None:
            raise HTTPException(401, "wrong e-mail or password")
        with tenant_scope(found.tenant_id) as session:
            token = auth.start_session(session, found, settings.session_hours)
            tenant = tenant_row(session, found)
            name = tenant.name
        return {"token": token, "email": found.email, "role": found.role, "workspace": name}

    # --- member ------------------------------------------------------------------------------

    @app.post("/auth/logout")
    def logout(user: User_, request: Request) -> dict[str, str]:
        token = request.headers.get("authorization", "").partition(" ")[2].strip()
        with tenant_scope(user.tenant_id) as session:
            auth.end_session(session, token)
        return {"status": "signed out"}

    def policy_payload(level: str) -> dict[str, Any]:
        return {
            "active": operating.point(level).as_dict(),
            "points": [p.as_dict() for p in operating.points().values()],
            "system": "G1: answer when the top passage's rerank score is at least the threshold",
            "support_note": SUPPORT_NOTE,
        }

    @app.get("/me")
    def me(user: User_) -> dict[str, Any]:
        with tenant_scope(user.tenant_id) as session:
            tenant = tenant_row(session, user)
            return {
                "email": user.email,
                "role": user.role,
                "workspace": tenant.name,
                "policy": policy_payload(tenant.operating_point),
            }

    @app.post("/ask")
    def ask(body: AskRequest, user: User_) -> dict[str, Any]:
        question = body.question.strip()
        if not question or len(question) > settings.max_question_chars:
            raise HTTPException(422, f"question must be 1-{settings.max_question_chars} characters")
        if not rate.hit(f"ask:{user.user_id}", settings.ask_limit, settings.ask_window_seconds):
            raise HTTPException(429, "too many questions; wait a minute")
        parts = get_components()
        with tenant_scope(user.tenant_id) as session:
            tenant = tenant_row(session, user)
            point = operating.point(tenant.operating_point)
            titles = {
                str(i): t
                for i, t in session.execute(
                    select(Document.id, Document.title).where(Document.tenant_id == user.tenant_id)
                ).all()
            }
            result = answer(
                session, user.tenant_id, question, parts.retriever, parts.generator, point,
                parts.verifier, titles,
            )  # fmt: skip
            payload = result.as_dict()
            trace = payload.pop("trace")
            row = Question(
                id=uuid.uuid4(),
                tenant_id=user.tenant_id,
                user_id=user.user_id,
                question=question,
                decision=result.decision,
                reason_code=result.reason_code,
                operating_point=point.level,
                retrieval_score=result.retrieval_score,
                response=json.loads(json.dumps(payload, default=str)),
                trace=json.loads(json.dumps(trace, default=str)),
                created_at=datetime.now(UTC),
            )
            session.add(row)
        return payload | {"question_id": str(row.id), "support_note": SUPPORT_NOTE}

    @app.post("/feedback")
    def feedback(body: FeedbackRequest, user: User_) -> dict[str, str]:
        with tenant_scope(user.tenant_id) as session:
            question = session.scalar(
                select(Question).where(
                    Question.id == body.question_id, Question.tenant_id == user.tenant_id
                )
            )
            if question is None:
                raise HTTPException(404, "question not found")
            session.execute(
                delete(Feedback).where(
                    Feedback.question_id == body.question_id, Feedback.user_id == user.user_id
                )
            )
            session.add(
                Feedback(
                    tenant_id=user.tenant_id,
                    question_id=body.question_id,
                    user_id=user.user_id,
                    rating=body.rating,
                    comment=body.comment.strip(),
                    created_at=datetime.now(UTC),
                )
            )
        return {"status": "recorded"}

    # --- admin -------------------------------------------------------------------------------

    @app.get("/admin/documents")
    def list_documents(user: Admin_) -> list[dict[str, Any]]:
        with tenant_scope(user.tenant_id) as session:
            counts = dict(
                session.execute(
                    select(Chunk.document_id, func.count())
                    .where(Chunk.tenant_id == user.tenant_id)
                    .group_by(Chunk.document_id)
                ).all()
            )
            docs = session.scalars(
                select(Document)
                .where(Document.tenant_id == user.tenant_id)
                .order_by(Document.created_at.desc())
            ).all()
            return [
                {
                    "id": str(d.id),
                    "title": d.title,
                    "media_type": d.media_type,
                    "bytes": d.bytes,
                    "status": d.status,
                    "error": d.error,
                    "attribution": d.attribution,
                    "chunks": counts.get(d.id, 0),
                    "created_at": d.created_at.isoformat(),
                }
                for d in docs
            ]

    @app.post("/admin/documents", status_code=202)
    async def upload(
        user: Admin_,
        file: Annotated[UploadFile, File()],
        title: Annotated[str, Form(max_length=500)] = "",
        attribution: Annotated[str, Form(max_length=2000)] = "",
    ) -> dict[str, Any]:
        data = await file.read(settings.max_upload_bytes + 1)
        if len(data) > settings.max_upload_bytes:
            raise HTTPException(413, f"file larger than {settings.max_upload_bytes} bytes")
        if not data:
            raise HTTPException(422, "empty file")
        try:
            media_type = sniff(data)
        except UnsupportedDocument as exc:
            raise HTTPException(415, f"unsupported file type: {exc}") from exc
        filename = (file.filename or "upload")[:255]
        sha = hashlib.sha256(data).hexdigest()
        with tenant_scope(user.tenant_id) as session:
            existing = session.scalar(
                select(Document).where(Document.tenant_id == user.tenant_id, Document.sha256 == sha)
            )
            if existing is not None:
                raise HTTPException(
                    409, f"this file is already in the workspace ({existing.title})"
                )
            document = Document(
                id=uuid.uuid4(),
                tenant_id=user.tenant_id,
                title=(title.strip() or filename),
                media_type=media_type,
                sha256=sha,
                bytes=len(data),
                attribution=attribution.strip(),
                status="queued",
                error="",
                uploaded_by=user.user_id,
                created_at=datetime.now(UTC),
            )
            session.add(document)
            audit(session, user, "document.upload", document_id=str(document.id),
                  title=document.title, sha256=sha, bytes=len(data))  # fmt: skip
        get_enqueue()(str(user.tenant_id), str(document.id), filename, data)
        return {"id": str(document.id), "status": "queued"}

    @app.delete("/admin/documents/{document_id}")
    def delete_document(document_id: uuid.UUID, user: Admin_) -> dict[str, str]:
        with tenant_scope(user.tenant_id) as session:
            document = session.scalar(
                select(Document).where(
                    Document.id == document_id, Document.tenant_id == user.tenant_id
                )
            )
            if document is None:
                raise HTTPException(404, "document not found")
            audit(session, user, "document.delete", document_id=str(document.id),
                  title=document.title)  # fmt: skip
            session.delete(document)
        return {"status": "deleted"}

    @app.get("/admin/settings")
    def get_tenant_settings(user: Admin_) -> dict[str, Any]:
        with tenant_scope(user.tenant_id) as session:
            tenant = tenant_row(session, user)
            return {"workspace": tenant.name, "policy": policy_payload(tenant.operating_point)}

    @app.put("/admin/settings")
    def put_tenant_settings(body: SettingsRequest, user: Admin_) -> dict[str, Any]:
        with tenant_scope(user.tenant_id) as session:
            tenant = tenant_row(session, user)
            before = tenant.operating_point
            tenant.operating_point = body.operating_point
            audit(session, user, "settings.operating_point", before=before,
                  after=body.operating_point)  # fmt: skip
            return {"workspace": tenant.name, "policy": policy_payload(tenant.operating_point)}

    @app.get("/admin/traces")
    def list_traces(user: Admin_, limit: int = 50) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 200))
        with tenant_scope(user.tenant_id) as session:
            rows = session.scalars(
                select(Question)
                .where(Question.tenant_id == user.tenant_id)
                .order_by(Question.created_at.desc())
                .limit(limit)
            ).all()
            ratings = dict(
                session.execute(
                    select(Feedback.question_id, Feedback.rating).where(
                        Feedback.tenant_id == user.tenant_id
                    )
                ).all()
            )
            return [
                {
                    "id": str(q.id),
                    "question": q.question,
                    "decision": q.decision,
                    "reason_code": q.reason_code,
                    "operating_point": q.operating_point,
                    "retrieval_score": q.retrieval_score,
                    "seconds": round(sum(s.get("seconds", 0) for s in q.trace.get("steps", [])), 3),
                    "feedback": ratings.get(q.id),
                    "created_at": q.created_at.isoformat(),
                }
                for q in rows
            ]

    @app.get("/admin/traces/{question_id}")
    def get_trace(question_id: uuid.UUID, user: Admin_) -> dict[str, Any]:
        with tenant_scope(user.tenant_id) as session:
            q = session.scalar(
                select(Question).where(
                    Question.id == question_id, Question.tenant_id == user.tenant_id
                )
            )
            if q is None:
                raise HTTPException(404, "trace not found")
            notes = session.scalars(
                select(Feedback).where(
                    Feedback.question_id == q.id, Feedback.tenant_id == user.tenant_id
                )
            ).all()
            return {
                "id": str(q.id),
                "question": q.question,
                "decision": q.decision,
                "reason_code": q.reason_code,
                "operating_point": q.operating_point,
                "retrieval_score": q.retrieval_score,
                "response": q.response,
                "trace": q.trace,
                "feedback": [{"rating": f.rating, "comment": f.comment} for f in notes],
                "created_at": q.created_at.isoformat(),
            }

    @app.get("/admin/audit")
    def list_audit(user: Admin_, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 500))
        with tenant_scope(user.tenant_id) as session:
            emails = dict(
                session.execute(
                    select(User.id, User.email).where(User.tenant_id == user.tenant_id)
                ).all()
            )
            rows = session.scalars(
                select(AuditEntry)
                .where(AuditEntry.tenant_id == user.tenant_id)
                .order_by(AuditEntry.id.desc())
                .limit(limit)
            ).all()
            return [
                {
                    "action": a.action,
                    "user": emails.get(a.user_id, str(a.user_id)) if a.user_id else None,
                    "detail": a.detail,
                    "created_at": a.created_at.isoformat(),
                }
                for a in rows
            ]

    @app.get("/admin/users")
    def list_users(user: Admin_) -> list[dict[str, Any]]:
        with tenant_scope(user.tenant_id) as session:
            rows = session.scalars(
                select(User).where(User.tenant_id == user.tenant_id).order_by(User.email)
            ).all()
            return [
                {"id": str(u.id), "email": u.email, "role": u.role, "disabled": u.disabled}
                for u in rows
            ]

    @app.post("/admin/users", status_code=201)
    def create_user(body: NewUserRequest, user: Admin_) -> dict[str, str]:
        try:
            new = auth.new_user(user.tenant_id, body.email, body.password, body.role)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        with anonymous_scope() as session:
            taken = session.execute(
                select(func.count()).select_from(func.gc_login_lookup(new.email))
            ).scalar_one()
        if taken:
            raise HTTPException(409, "a user with this e-mail already exists")
        with tenant_scope(user.tenant_id) as session:
            session.add(new)
            audit(session, user, "user.create", email=new.email, role=new.role)
        return {"id": str(new.id), "email": new.email, "role": new.role}

    @app.get("/admin/evaluation")
    def evaluation(user: Admin_) -> dict[str, Any]:
        text = (
            resources.files("groundcheck.data").joinpath("results_tables.json").read_text("utf-8")
        )
        data: dict[str, Any] = json.loads(text)
        return data | {"support_note": SUPPORT_NOTE}

    return app


app = create_app()
