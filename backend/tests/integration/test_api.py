"""API tests against real PostgreSQL: auth on every route, roles, uploads, ask, feedback,
traces, audit, settings, and tenant isolation (row-level security plus explicit filters)."""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Sequence
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from groundcheck import auth
from groundcheck.db.models import Tenant
from groundcheck.db.session import session_scope
from groundcheck.generation.ollama import Claim, Generation
from groundcheck.ratelimit import MemoryLimiter
from groundcheck.retrieval.hybrid import HybridRetriever

pytestmark = pytest.mark.integration
PASSWORD = "correct-horse-battery"
DOC_A = b"# Orchard\n\nThe Zebulon orchard grows 412 quince trees on the northern slope."
DOC_B = b"# Harbour\n\nThe Quillon harbour has a lighthouse painted in teal stripes."


def words(value: str) -> set[str]:
    return {w.strip(".,?!;:'\"()").lower() for w in value.split()} - {""}


class OverlapReranker:
    """Logit = 20 x (share of question words found in the passage) - 3."""

    def logits(self, pairs: list[tuple[str, str]], batch_size: int = 8) -> np.ndarray:
        out = []
        for question, passage in pairs:
            q = words(question)
            out.append([20 * len(q & words(passage)) / max(1, len(q)) - 3])
        return np.array(out, dtype=float)


class EchoGenerator:
    """Answers with the first sentence of the top passage, cited."""

    def generate(self, question: str, passages: Sequence[tuple[str, str]]) -> Generation:
        cid, body = passages[0]
        sentence = body.split("\n")[-1].split(". ")[0].rstrip(".") + "."
        return Generation([Claim(sentence, [cid])], True, "{}", False, {})


@pytest.fixture
def client(pg_url: str, fake_embedder: Any) -> Iterator[TestClient]:
    from groundcheck.api.app import Components, create_app
    from groundcheck.config import get_settings
    from groundcheck.db.session import engine
    from groundcheck.worker import ingest_document

    get_settings.cache_clear()
    engine.cache_clear()
    retriever = HybridRetriever(fake_embedder, OverlapReranker())  # type: ignore[arg-type]
    parts = Components(retriever, EchoGenerator(), None, fake_embedder)

    def enqueue(tenant_id: str, document_id: str, filename: str, data: bytes) -> None:
        ingest_document(tenant_id, document_id, filename, data, fake_embedder)

    app = create_app(lambda: parts, MemoryLimiter(), enqueue)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def tenants(client: TestClient) -> dict[str, dict[str, Any]]:
    """Two workspaces, each with an admin and a member."""
    out: dict[str, dict[str, Any]] = {}
    with session_scope() as session:
        for key in ("a", "b"):
            tenant = Tenant(id=uuid.uuid4(), name=f"ws-{key}-{uuid.uuid4().hex[:6]}")
            session.add(tenant)
            session.flush()
            users = {}
            for role in ("admin", "member"):
                email = f"{role}-{key}-{uuid.uuid4().hex[:6]}@example.test"
                session.add(auth.new_user(tenant.id, email, PASSWORD, role))
                users[role] = email
            out[key] = {"id": tenant.id, "name": tenant.name, **users}
    for key in out:
        for role in ("admin", "member"):
            reply = client.post("/auth/login", json={"email": out[key][role], "password": PASSWORD})
            assert reply.status_code == 200, reply.text
            out[key][f"{role}_headers"] = {"Authorization": f"Bearer {reply.json()['token']}"}
    return out


def upload(client: TestClient, headers: dict[str, str], name: str, data: bytes) -> Any:
    return client.post("/admin/documents", headers=headers, files={"file": (name, data)})


def test_every_route_needs_a_session(client: TestClient) -> None:
    public = {"/health", "/auth/login"}
    checked = 0
    for route in client.app.routes:  # type: ignore[attr-defined]
        path = getattr(route, "path", "")
        if path in public or not getattr(route, "methods", None) or path.startswith("/openapi"):
            continue
        for method in route.methods - {"HEAD", "OPTIONS"}:
            url = path.replace("{document_id}", str(uuid.uuid4())).replace(
                "{question_id}", str(uuid.uuid4())
            )
            reply = client.request(method, url, headers={"Authorization": "Bearer nonsense"})
            assert reply.status_code == 401, (method, path, reply.status_code)
            reply = client.request(method, url)
            assert reply.status_code == 401, (method, path, reply.status_code)
            checked += 1
    assert checked >= 15


def test_members_cannot_use_admin_routes(client: TestClient, tenants: dict[str, Any]) -> None:
    member = tenants["a"]["member_headers"]
    for route in client.app.routes:  # type: ignore[attr-defined]
        path = getattr(route, "path", "")
        if not path.startswith("/admin"):
            continue
        for method in route.methods - {"HEAD", "OPTIONS"}:
            url = path.replace("{document_id}", str(uuid.uuid4())).replace(
                "{question_id}", str(uuid.uuid4())
            )
            assert client.request(method, url, headers=member).status_code == 403, (method, path)


def freeze_limiter_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fixed-window limits reset at window edges; a fixed clock keeps the count deterministic."""
    monkeypatch.setattr("groundcheck.ratelimit.time.time", lambda: 1_800_000_030.0)


def test_login_failures_and_rate_limit(
    client: TestClient, tenants: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    freeze_limiter_clock(monkeypatch)
    email = tenants["a"]["member"]
    assert client.post("/auth/login", json={"email": email, "password": "wrong"}).status_code == 401
    unknown = {"email": "nobody@example.test", "password": "wrong"}
    assert client.post("/auth/login", json=unknown).status_code == 401
    codes = [
        client.post("/auth/login", json={"email": email, "password": "wrong"}).status_code
        for _ in range(12)
    ]
    assert 429 in codes


def test_logout_revokes_the_token(client: TestClient, tenants: dict[str, Any]) -> None:
    headers = tenants["b"]["member_headers"]
    assert client.get("/me", headers=headers).status_code == 200
    assert client.post("/auth/logout", headers=headers).status_code == 200
    assert client.get("/me", headers=headers).status_code == 401


def test_upload_checks(client: TestClient, tenants: dict[str, Any]) -> None:
    admin = tenants["a"]["admin_headers"]
    assert upload(client, admin, "x.bin", b"\x00\x01\x02\xff\xfe").status_code == 415
    assert upload(client, admin, "x.pdf", b"").status_code == 422
    big = b"a" * (10 * 1024 * 1024 + 1)
    assert upload(client, admin, "big.txt", big).status_code == 413
    # A file named .pdf whose content is text is accepted as text: the type comes from content.
    reply = upload(client, admin, "notes.pdf", b"Plain notes about the north wing.")
    assert reply.status_code == 202
    assert (
        upload(client, admin, "again.txt", b"Plain notes about the north wing.").status_code == 409
    )
    docs = client.get("/admin/documents", headers=admin).json()
    assert docs[0]["status"] == "ready" and docs[0]["media_type"] == "text/plain"


def test_ask_answers_abstains_and_records(client: TestClient, tenants: dict[str, Any]) -> None:
    admin, member = tenants["a"]["admin_headers"], tenants["a"]["member_headers"]
    assert upload(client, admin, "orchard.md", DOC_A).status_code == 202
    reply = client.post(
        "/ask",
        headers=member,
        json={"question": "How many quince trees grow in the Zebulon orchard?"},
    )
    body = reply.json()
    assert reply.status_code == 200, body
    assert body["decision"] == "answered"
    assert "412 quince trees" in body["claims"][0]["text"]
    assert body["claims"][0]["status"] == "unchecked"
    assert body["claims"][0]["cited_chunk_ids"][0] == body["sources"][0]["chunk_id"]
    assert body["operating_point"]["level"] == "0.2"
    assert "not the same as correctness" in body["support_note"]
    off = client.post("/ask", headers=member, json={"question": "What colour is the sky on Mars?"})
    assert off.json()["decision"] == "abstained"
    assert off.json()["reason_code"] in {"low_retrieval_score", "no_passages"}

    fb = {"question_id": body["question_id"], "rating": "down", "comment": "too short"}
    assert client.post("/feedback", headers=member, json=fb).status_code == 200
    traces = client.get("/admin/traces", headers=admin).json()
    assert {t["decision"] for t in traces} == {"answered", "abstained"}
    detail = client.get(f"/admin/traces/{body['question_id']}", headers=admin).json()
    assert [s["step"] for s in detail["trace"]["steps"]][:2] == ["retrieval", "decision-retrieval"]
    assert detail["feedback"] == [{"rating": "down", "comment": "too short"}]


def test_settings_change_is_audited(client: TestClient, tenants: dict[str, Any]) -> None:
    admin = tenants["b"]["admin_headers"]
    reply = client.put("/admin/settings", headers=admin, json={"operating_point": "0.5"})
    assert reply.json()["policy"]["active"]["level"] == "0.5"
    bad = client.put("/admin/settings", headers=admin, json={"operating_point": "0.3"})
    assert bad.status_code == 422
    me = client.get("/me", headers=tenants["b"]["member_headers"]).json()
    assert me["policy"]["active"]["statement"].startswith("54.0% answered, 42.9% of those wrong")
    audit = client.get("/admin/audit", headers=admin).json()
    assert audit[0]["action"] == "settings.operating_point"
    assert audit[0]["detail"] == {"before": "0.2", "after": "0.5"}


def test_admin_creates_users(client: TestClient, tenants: dict[str, Any]) -> None:
    admin = tenants["a"]["admin_headers"]
    email = f"new-{uuid.uuid4().hex[:6]}@example.test"
    body = {"email": email, "password": "short", "role": "member"}
    assert client.post("/admin/users", headers=admin, json=body).status_code == 422
    body["password"] = PASSWORD
    assert client.post("/admin/users", headers=admin, json=body).status_code == 201
    assert client.post("/admin/users", headers=admin, json=body).status_code == 409
    taken = {"email": tenants["b"]["member"], "password": PASSWORD, "role": "member"}
    assert client.post("/admin/users", headers=admin, json=taken).status_code == 409
    assert (
        client.post("/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200
    )


def test_evaluation_page_serves_the_generated_tables(
    client: TestClient, tenants: dict[str, Any]
) -> None:
    data = client.get("/admin/evaluation", headers=tenants["a"]["admin_headers"]).json()
    titles = [s["title"] for s in data["sections"]]
    assert "1. Fixed-coverage operating points (frozen thresholds)" in titles
    assert "evals/results/final/test_squad_selective.json" in data["sources"]


def test_tenants_cannot_reach_each_other(client: TestClient, tenants: dict[str, Any]) -> None:
    a_admin, b_admin = tenants["a"]["admin_headers"], tenants["b"]["admin_headers"]
    b_member = tenants["b"]["member_headers"]
    upload(client, a_admin, "orchard.md", DOC_A)
    upload(client, b_admin, "harbour.md", DOC_B)
    a_doc = next(d for d in client.get("/admin/documents", headers=a_admin).json())
    a_question = client.post(
        "/ask", headers=tenants["a"]["member_headers"],
        json={"question": "How many quince trees grow in the Zebulon orchard?"},
    ).json()  # fmt: skip
    # B asks A's question: it must not see A's passage.
    reply = client.post(
        "/ask", headers=b_member,
        json={"question": "How many quince trees grow in the Zebulon orchard?"},
    ).json()  # fmt: skip
    assert all("Zebulon" not in s["text"] for s in reply["sources"]), reply["sources"]
    assert reply["decision"] == "abstained"
    # B cannot list, delete or annotate A's rows.
    assert all(
        d["id"] != a_doc["id"] for d in client.get("/admin/documents", headers=b_admin).json()
    )
    assert client.delete(f"/admin/documents/{a_doc['id']}", headers=b_admin).status_code == 404
    assert (
        client.get(f"/admin/traces/{a_question['question_id']}", headers=b_admin).status_code == 404
    )
    fb = {"question_id": a_question["question_id"], "rating": "up"}
    assert client.post("/feedback", headers=b_member, json=fb).status_code == 404
    b_traces = client.get("/admin/traces", headers=b_admin).json()
    assert a_question["question_id"] not in {t["id"] for t in b_traces}
    assert len(b_traces) == 1  # only B's own question


def test_row_level_security_without_the_api(pg_url: str, tenants: dict[str, Any]) -> None:
    """The application role sees nothing without a tenant, and only its tenant with one."""
    from groundcheck.config import get_settings

    app_engine = create_engine(get_settings().app_database_url)
    tables = ["tenants", "documents", "chunks", "users", "sessions", "questions", "feedback",
              "audit_log"]  # fmt: skip
    a, b = str(tenants["a"]["id"]), str(tenants["b"]["id"])
    with app_engine.connect() as conn:
        for table in tables:
            assert conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0, table  # noqa: S608
        conn.execute(text("SELECT set_config('app.tenant_id', :t, false)"), {"t": b})
        for table in tables:
            column = "id" if table == "tenants" else "tenant_id"
            leaked = conn.execute(
                text(f"SELECT count(*) FROM {table} WHERE {column} = :a"),  # noqa: S608
                {"a": a},
            ).scalar_one()
            assert leaked == 0, table
        with pytest.raises(Exception, match="row-level security"):
            conn.execute(
                text("INSERT INTO audit_log (tenant_id, action, detail, created_at) "
                     "VALUES (:a, 'x', '{}', now())"), {"a": a},
            )  # fmt: skip
    app_engine.dispose()


def test_ask_rate_limit_and_question_length(
    client: TestClient, tenants: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    freeze_limiter_clock(monkeypatch)
    member = tenants["a"]["member_headers"]
    too_long = {"question": "x" * 1001}
    assert client.post("/ask", headers=member, json=too_long).status_code == 422
    codes = [
        client.post("/ask", headers=member, json={"question": "Anything here?"}).status_code
        for _ in range(31)
    ]
    assert codes[:30] == [200] * 30
    assert codes[30] == 429
