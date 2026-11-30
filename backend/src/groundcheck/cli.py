"""Administration from the command line (owner connection).

python -m groundcheck.cli create-workspace NAME
python -m groundcheck.cli create-user --workspace NAME --email E --role admin|member
    (password from GROUNDCHECK_NEW_USER_PASSWORD, else prompted; never an argument)
python -m groundcheck.cli ingest --workspace NAME FILE [FILE ...] [--attribution TEXT]
"""

from __future__ import annotations

import argparse
import getpass
import hashlib
import os
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from groundcheck import auth
from groundcheck.db.models import AuditEntry, Tenant, User
from groundcheck.db.session import session_scope


def workspace(session: Session, name: str) -> Tenant:
    tenant = session.scalar(select(Tenant).where(Tenant.name == name))
    if tenant is None:
        raise SystemExit(f"workspace {name!r} does not exist")
    return tenant


def note(session: Session, tenant: Tenant, action: str, **detail: str) -> None:
    session.add(
        AuditEntry(
            tenant_id=tenant.id,
            user_id=None,
            action=action,
            detail={"by": "command line", **detail},
            created_at=datetime.now(UTC),
        )
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="groundcheck.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("create-workspace")
    p.add_argument("name")
    p = sub.add_parser("create-user")
    p.add_argument("--workspace", required=True)
    p.add_argument("--email", required=True)
    p.add_argument("--role", choices=auth.ROLES, required=True)
    p = sub.add_parser("ingest")
    p.add_argument("--workspace", required=True)
    p.add_argument("--attribution", default="")
    p.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args(argv)

    if args.command == "create-workspace":
        with session_scope() as session:
            if session.scalar(select(Tenant).where(Tenant.name == args.name)) is None:
                tenant = Tenant(id=uuid.uuid4(), name=args.name, operating_point="0.2")
                session.add(tenant)
                session.flush()
                note(session, tenant, "workspace.create", name=args.name)
                print(f"created workspace {args.name}")
            else:
                print(f"workspace {args.name} already exists")
        return 0

    if args.command == "create-user":
        password = os.environ.get("GROUNDCHECK_NEW_USER_PASSWORD") or getpass.getpass("Password: ")
        with session_scope() as session:
            tenant = workspace(session, args.workspace)
            email = args.email.strip().lower()
            if session.scalar(select(User).where(User.email == email)) is not None:
                print(f"user {email} already exists")
                return 0
            try:
                session.add(auth.new_user(tenant.id, email, password, args.role))
            except ValueError as exc:
                raise SystemExit(str(exc)) from exc
            note(session, tenant, "user.create", email=email, role=args.role)
        print(f"created {args.role} {email} in {args.workspace}")
        return 0

    from groundcheck.ingest.parsers import parse
    from groundcheck.ingest.service import ingest_sections
    from groundcheck.worker import embedder

    with session_scope() as session:
        tenant = workspace(session, args.workspace)
        for path in args.files:
            data = path.read_bytes()
            parsed = parse(data, path.name)
            sha = hashlib.sha256(data).hexdigest()
            document = ingest_sections(
                session, tenant.id, path.stem, parsed.sections, sha256=sha,
                media_type=parsed.media_type, size=len(data), embedder=embedder(),
                attribution=args.attribution,
            )  # fmt: skip
            note(session, tenant, "document.ingest", title=document.title, sha256=sha)
            print(f"ingested {path.name} ({document.status})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
