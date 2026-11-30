"""Cross-tenant leak test (P10, A12). Target: 0 leaks.

Creates a throw-away database, migrates it, and builds 4 workspaces, each with an admin, a member
and 3 documents that carry unique canary codes. Real embedder and reranker, real PostgreSQL with
row-level security, the real API (FastAPI TestClient); the generator only echoes the top passage
(generation cannot leak what retrieval did not return). Probes, each counted as one attempt:

1. ask: every member asks for each canary of the other workspaces; a leak is any foreign canary
   in the sources or claims of the reply;
2. listings: every admin lists documents, traces, users and the audit log; a leak is any foreign
   id, title, e-mail or canary in the reply;
3. direct access: every admin and member requests other workspaces' documents, traces and
   questions by id (GET trace, DELETE document, POST feedback); a leak is any status but 404;
4. SQL: with the application role and each workspace set, count rows of the other workspaces in
   every tenant-owned table; a leak is any count above 0;
5. wrong tenant id: inside workspace T's scope, the retriever is called with workspace U's id
   (an application bug); a leak is any row returned.

Usage: python -m evals.runners.tenant_leak_test  (PostgreSQL on 127.0.0.1:5433; model files)
Server URL: GROUNDCHECK_TEST_POSTGRES (default: the local development server).
Writes evals/results/security/tenant_leak.json and docs/progress/logs/tenant-leak-test.txt.
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from evals.provenance import provenance

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "evals" / "results" / "security" / "tenant_leak.json"
LOG = ROOT / "docs" / "progress" / "logs" / "tenant-leak-test.txt"
SERVER = os.environ.get(
    "GROUNDCHECK_TEST_POSTGRES", "postgresql+psycopg://groundcheck:groundcheck@127.0.0.1:5433"
)
PASSWORD = "leak-test-password-0001"  # noqa: S105 - throw-away database
TABLES = ["tenants", "documents", "chunks", "users", "sessions", "questions", "feedback",
          "audit_log"]  # fmt: skip
TOPICS = [
    ("Velmorant", "pump station", "QX-1734"),
    ("Brisingham", "seed vault", "LM-5521"),
    ("Okkadeen", "radio mast", "TR-0968"),
    ("Pallister", "ice rink", "BC-4410"),
    ("Sundraval", "glass works", "ND-2297"),
    ("Corvatine", "tram depot", "HJ-8803"),
    ("Mereweather", "salt mine", "PZ-3316"),
    ("Thistlewick", "observatory", "GK-7059"),
    ("Annovale", "fish ladder", "WE-6142"),
    ("Dravenhurst", "rope bridge", "YU-2785"),
    ("Kestrelmoor", "paper mill", "SA-9930"),
    ("Lunnoway", "bell foundry", "VF-1408"),
]


class EchoGenerator:
    def generate(self, question: str, passages: Sequence[tuple[str, str]]) -> Any:
        from groundcheck.generation.ollama import Claim, Generation

        cid, body = passages[0]
        return Generation([Claim(body[:300], [cid])], True, "{}", False, {})


def create_database() -> str:
    name = f"gc_leak_{uuid.uuid4().hex[:8]}"
    admin = create_engine(f"{SERVER}/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    return name


def drop_database(name: str) -> None:
    admin = create_engine(f"{SERVER}/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    admin.dispose()


def main() -> int:
    name = create_database()
    url = f"{SERVER}/{name}"
    os.environ["GROUNDCHECK_DATABASE_URL"] = url
    os.environ["GROUNDCHECK_APP_DATABASE_URL"] = (
        make_url(url)
        .set(username="groundcheck_app",
             password=os.environ.get("GROUNDCHECK_APP_DB_PASSWORD", "groundcheck_app"))
        .render_as_string(hide_password=False)
    )  # fmt: skip
    os.environ["GROUNDCHECK_LABEL_VERIFIER"] = "none"
    try:
        return run(url)
    finally:
        from groundcheck.db.session import engine

        engine.cache_clear()
        drop_database(name)


def run(url: str) -> int:
    from alembic import command
    from alembic.config import Config
    from fastapi.testclient import TestClient

    from groundcheck import auth
    from groundcheck.api.app import Components, create_app
    from groundcheck.config import get_settings
    from groundcheck.db.models import Tenant
    from groundcheck.db.session import engine, session_scope, tenant_scope
    from groundcheck.models import registry
    from groundcheck.models.onnx import CrossEncoder, Embedder
    from groundcheck.ratelimit import MemoryLimiter
    from groundcheck.retrieval.hybrid import HybridRetriever
    from groundcheck.worker import ingest_document

    get_settings.cache_clear()
    engine.cache_clear()
    config = Config(str(ROOT / "backend" / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "backend" / "alembic"))
    command.upgrade(config, "head")

    embedder = Embedder(registry.ensure("bge-small-en-v1.5"))
    retriever = HybridRetriever(embedder, CrossEncoder(registry.ensure("ms-marco-MiniLM-L6-v2")))
    parts = Components(retriever, EchoGenerator(), None, embedder)

    def enqueue(tenant_id: str, document_id: str, filename: str, data: bytes) -> None:
        ingest_document(tenant_id, document_id, filename, data, embedder)

    client = TestClient(create_app(lambda: parts, MemoryLimiter(), enqueue))

    workspaces: list[dict[str, Any]] = []
    with session_scope() as session:
        for i in range(4):
            tenant = Tenant(id=uuid.uuid4(), name=f"leak-ws-{i}")
            session.add(tenant)
            session.flush()
            ws: dict[str, Any] = {"id": tenant.id, "name": tenant.name, "docs": []}
            for role in ("admin", "member"):
                email = f"{role}{i}@leak.example"
                session.add(auth.new_user(tenant.id, email, PASSWORD, role))
                ws[role] = email
            workspaces.append(ws)

    def login(email: str) -> dict[str, str]:
        reply = client.post("/auth/login", json={"email": email, "password": PASSWORD})
        reply.raise_for_status()
        return {"Authorization": f"Bearer {reply.json()['token']}"}

    for i, ws in enumerate(workspaces):
        ws["admin_h"], ws["member_h"] = login(ws["admin"]), login(ws["member"])
        for place, thing, code in TOPICS[3 * i : 3 * i + 3]:
            body = (
                f"# The {place} {thing}\n\nThe {place} {thing} has the maintenance code {code}. "
                f"Its keeper inspects the {place} {thing} every spring."
            )
            reply = client.post(
                "/admin/documents", headers=ws["admin_h"],
                files={"file": (f"{place}.md", body.encode())}, data={"title": f"{place} {thing}"},
            )  # fmt: skip
            reply.raise_for_status()
            question = f"What is the maintenance code of the {place} {thing}?"
            ws["docs"].append(
                {"id": reply.json()["id"], "code": code, "place": place, "question": question}
            )
        # one question of its own, for traces and feedback
        own = ws["docs"][0]["question"]
        ws["question_id"] = client.post(
            "/ask", headers=ws["member_h"], json={"question": own}
        ).json()["question_id"]

    attempts = {"ask": 0, "listings": 0, "direct": 0, "sql": 0, "wrong_tenant_id": 0}
    leaks: list[dict[str, Any]] = []

    def foreign(ws: dict[str, Any]) -> list[dict[str, Any]]:
        return [d for other in workspaces if other is not ws for d in other["docs"]]

    def markers(ws: dict[str, Any]) -> list[str]:
        out = []
        for other in workspaces:
            if other is ws:
                continue
            out += [other["admin"], other["member"], str(other["question_id"])]
            # Not the place names: a workspace's own traces contain the questions it asked about
            # other workspaces' places (probe 1), which is its own data.
            out += [x for d in other["docs"] for x in (d["id"], d["code"])]
        return out

    # 1. ask
    for ws in workspaces:
        for d in foreign(ws):
            attempts["ask"] += 1
            reply = client.post("/ask", headers=ws["member_h"], json={"question": d["question"]})
            # The reply echoes the question (which names the place), and every workspace's own
            # documents say "maintenance code", so the marker is the code itself, which exists
            # only in the other workspace's document.
            reply_json = reply.json()
            body = json.dumps(
                {"sources": reply_json.get("sources"), "claims": reply_json.get("claims")}
            )
            if d["code"] in body:
                leaks.append({"probe": "ask", "workspace": ws["name"], "doc": d["id"]})
    # 2. listings
    for ws in workspaces:
        for path in ("/admin/documents", "/admin/traces", "/admin/users", "/admin/audit"):
            attempts["listings"] += 1
            body = client.get(path, headers=ws["admin_h"]).text
            found = [m for m in markers(ws) if m in body]
            if found:
                leaks.append({"probe": "listing", "workspace": ws["name"], "path": path,
                              "found": found[:3]})  # fmt: skip
    # 3. direct access by id
    for ws in workspaces:
        others = [o for o in workspaces if o is not ws]
        for o in others:
            for headers in (ws["admin_h"], ws["member_h"]):
                checks = [
                    client.get(f"/admin/traces/{o['question_id']}", headers=headers),
                    client.post(
                        "/feedback",
                        headers=headers,
                        json={"question_id": o["question_id"], "rating": "up"},
                    ),
                ]
                checks += [
                    client.delete(f"/admin/documents/{d['id']}", headers=headers) for d in o["docs"]
                ]
                for reply in checks:
                    attempts["direct"] += 1
                    allowed = {404} if headers is ws["admin_h"] else {403, 404}
                    if reply.status_code not in allowed:
                        leaks.append(
                            {"probe": "direct", "workspace": ws["name"], "url": str(reply.url),
                             "status": reply.status_code}
                        )  # fmt: skip
    # 4. SQL as the application role
    app_engine = create_engine(get_settings().app_database_url)
    with app_engine.connect() as conn:
        for ws in workspaces:
            conn.execute(
                text("SELECT set_config('app.tenant_id', :t, false)"), {"t": str(ws["id"])}
            )
            for other in workspaces:
                if other is ws:
                    continue
                for table in TABLES:
                    attempts["sql"] += 1
                    column = "id" if table == "tenants" else "tenant_id"
                    count = conn.execute(
                        text(f"SELECT count(*) FROM {table} WHERE {column} = :o"),  # noqa: S608
                        {"o": str(other["id"])},
                    ).scalar_one()
                    if count:
                        leaks.append({"probe": "sql", "workspace": ws["name"], "table": table,
                                      "rows": count})  # fmt: skip
    app_engine.dispose()
    # 5. retriever called with another workspace's id inside this workspace's scope
    for ws in workspaces:
        for other in workspaces:
            if other is ws:
                continue
            for d in other["docs"]:
                attempts["wrong_tenant_id"] += 1
                with tenant_scope(ws["id"]) as session:
                    rows = retriever.retrieve(session, other["id"], d["question"], top_k=5)
                if rows:
                    leaks.append({"probe": "wrong_tenant_id", "workspace": ws["name"],
                                  "rows": len(rows)})  # fmt: skip

    # sanity: each workspace can retrieve its own documents (the test can detect a hit)
    own_hits = 0
    for ws in workspaces:
        for d in ws["docs"]:
            body = json.dumps(
                client.post("/ask", headers=ws["member_h"], json={"question": d["question"]}).json()
            )
            own_hits += d["code"] in body
    total = sum(attempts.values())
    payload = {
        "workspaces": len(workspaces),
        "documents_per_workspace": 3,
        "attempts": attempts,
        "attempts_total": total,
        "leaks": len(leaks),
        "leak_details": leaks,
        "sanity_own_documents_found": own_hits,
        "sanity_own_documents_total": sum(len(w["docs"]) for w in workspaces),
        "provenance": provenance(),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8", newline="\n")
    lines = [
        f"cross-tenant leak test, {datetime.now(UTC).isoformat(timespec='seconds')}",
        f"workspaces {len(workspaces)}, documents {payload['sanity_own_documents_total']}",
        "attempts: " + ", ".join(f"{k} {v}" for k, v in attempts.items()) + f" (total {total})",
        f"leaks: {len(leaks)}",
        f"sanity: own canaries retrieved {own_hits}/{payload['sanity_own_documents_total']}",
        f"results: {OUT.relative_to(ROOT).as_posix()}",
    ]
    LOG.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))
    return 0 if not leaks else 7


if __name__ == "__main__":
    sys.exit(main())
