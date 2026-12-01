"""Demo corpus (D3, ADR-0015): The Twelve-Factor App, MIT, pinned commit, sha256-verified.

  python -m groundcheck.demo download   # fetch the 15 pages into data/demo/ (gitignored, R8)
  python -m groundcheck.demo seed       # workspace "demo" at the 50% operating point, its admin
                                        # and member, the 15 pages

Seeding reads the users' e-mails and passwords from the environment, never from arguments:
GROUNDCHECK_DEMO_ADMIN_EMAIL, GROUNDCHECK_DEMO_ADMIN_PASSWORD, GROUNDCHECK_DEMO_MEMBER_EMAIL,
GROUNDCHECK_DEMO_MEMBER_PASSWORD. Running it twice changes nothing.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import uuid
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import select

from groundcheck import auth
from groundcheck.db.models import AuditEntry, Tenant, User
from groundcheck.db.session import session_scope

WORKSPACE = "demo"
# The demo workspace uses the frozen 50% operating point: on these pages the product default
# (20%) goes on to generate for 1 of 11 covered questions, the 50% point for 7 of 11
# (docs/progress/logs/demo-corpus-scores.txt). The product default stays 20% (ADR-0014).
DEMO_OPERATING_POINT = "0.5"


def manifest() -> dict[str, Any]:
    text = resources.files("groundcheck.data").joinpath("demo_corpus.json").read_text("utf-8")
    data: dict[str, Any] = json.loads(text)
    return data


def demo_dir() -> Path:
    default = Path(__file__).resolve().parents[3] / "data" / "demo"
    return Path(os.environ.get("GROUNDCHECK_DEMO_DIR", default))


def download() -> list[Path]:
    """Fetch every page once; every copy on disk must match its pinned sha256."""
    out = []
    target_dir = demo_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    for entry in manifest()["files"]:
        path = target_dir / entry["name"]
        if not path.exists():
            reply = httpx.get(entry["url"], timeout=60, follow_redirects=True)
            reply.raise_for_status()
            path.write_bytes(reply.content)
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            path.unlink()
            raise SystemExit(f"{entry['name']}: sha256 does not match the pinned value")
        out.append(path)
    return out


def title_of(text: str, fallback: str) -> str:
    """The page's first heading (ATX or setext), else the file stem."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("## ") or line.startswith("# "):
            return line.lstrip("#").strip()
        if i + 1 < len(lines) and set(lines[i + 1].strip()) == {"="} and line.strip():
            return line.strip()
    return fallback


def env(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise SystemExit(f"set {name} (see .env.example)")
    return value


def seed() -> int:
    from groundcheck.ingest.parsers import parse
    from groundcheck.ingest.service import ingest_sections
    from groundcheck.worker import embedder

    files = download()
    data = manifest()
    users = [
        (env("GROUNDCHECK_DEMO_ADMIN_EMAIL"), env("GROUNDCHECK_DEMO_ADMIN_PASSWORD"), "admin"),
        (env("GROUNDCHECK_DEMO_MEMBER_EMAIL"), env("GROUNDCHECK_DEMO_MEMBER_PASSWORD"), "member"),
    ]
    with session_scope() as session:
        tenant = session.scalar(select(Tenant).where(Tenant.name == WORKSPACE))
        if tenant is None:
            tenant = Tenant(id=uuid.uuid4(), name=WORKSPACE, operating_point=DEMO_OPERATING_POINT)
            session.add(tenant)
            session.flush()
        if tenant.operating_point != DEMO_OPERATING_POINT:
            session.add(
                AuditEntry(
                    tenant_id=tenant.id,
                    user_id=None,
                    action="settings.operating_point",
                    detail={"by": "demo seed", "before": tenant.operating_point,
                            "after": DEMO_OPERATING_POINT},
                    created_at=datetime.now(UTC),
                )
            )  # fmt: skip
            tenant.operating_point = DEMO_OPERATING_POINT
        for email, password, role in users:
            if session.scalar(select(User).where(User.email == email.strip().lower())) is None:
                session.add(auth.new_user(tenant.id, email, password, role))
        for path in files:
            raw = path.read_bytes()
            parsed = parse(raw, path.name)
            text = raw.decode("utf-8")
            ingest_sections(
                session, tenant.id, title_of(text, path.stem), parsed.sections,
                sha256=hashlib.sha256(raw).hexdigest(), media_type=parsed.media_type,
                size=len(raw), embedder=embedder(), attribution=data["attribution"],
            )  # fmt: skip
        session.add(
            AuditEntry(
                tenant_id=tenant.id,
                user_id=None,
                action="demo.seed",
                detail={"by": "command line", "commit": data["commit"], "files": len(files)},
                created_at=datetime.now(UTC),
            )
        )
    print(f"seeded workspace {WORKSPACE!r}: {len(files)} pages, 2 users")
    return 0


def main(argv: list[str]) -> int:
    command = argv[0] if argv else ""
    if command == "download":
        print(f"{len(download())} pages verified in {demo_dir()}")
        return 0
    if command == "seed":
        return seed()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
