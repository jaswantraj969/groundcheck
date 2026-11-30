"""Users, sessions, traces, feedback, audit log, operating point; row-level security.

- tenants.alpha is replaced by tenants.operating_point (ADR-0014).
- Every tenant-owned table has row-level security, FORCED, keyed on the transaction-local
  setting app.tenant_id. The application connects as the role groundcheck_app (no superuser,
  no BYPASSRLS), so it sees only the rows of the tenant set for its transaction; with no tenant
  set it sees nothing.
- Two SECURITY DEFINER functions look up a user by e-mail (login) and a session by token hash,
  before any tenant is known; they return only the columns needed and nothing else.

Revision ID: 0002
Revises: 0001
"""

import os

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

APP_ROLE = "groundcheck_app"
TENANT_TABLES = ("documents", "chunks", "users", "sessions", "questions", "feedback", "audit_log")
TENANT_EXPR = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def _tenant_fk() -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        "tenant_id",
        UUID(as_uuid=True),
        sa.ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )


def upgrade() -> None:
    op.drop_column("tenants", "alpha")
    op.add_column(
        "tenants",
        sa.Column("operating_point", sa.String(8), nullable=False, server_default="0.2"),
    )
    op.create_check_constraint(
        "ck_tenants_operating_point", "tenants", "operating_point IN ('0.1', '0.2', '0.5')"
    )
    op.add_column("documents", sa.Column("error", sa.Text, nullable=False, server_default=""))
    op.add_column("documents", sa.Column("uploaded_by", UUID(as_uuid=True), nullable=True))

    op.create_table(
        "users",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        _tenant_fk(),
        sa.Column("email", sa.String(320), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text, nullable=False),
        sa.Column("role", sa.String(10), nullable=False),
        sa.Column("disabled", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('admin', 'member')", name="ck_users_role"),
    )
    op.create_table(
        "sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        _tenant_fk(),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "questions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        _tenant_fk(),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("question", sa.Text, nullable=False),
        sa.Column("decision", sa.String(20), nullable=False),
        sa.Column("reason_code", sa.String(40), nullable=False),
        sa.Column("operating_point", sa.String(8), nullable=False),
        sa.Column("retrieval_score", sa.Float, nullable=True),
        sa.Column("response", JSONB, nullable=False),
        sa.Column("trace", JSONB, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )
    op.create_table(
        "feedback",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        _tenant_fk(),
        sa.Column(
            "question_id",
            UUID(as_uuid=True),
            sa.ForeignKey("questions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("rating", sa.String(4), nullable=False),
        sa.Column("comment", sa.Text, nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("rating IN ('up', 'down')", name="ck_feedback_rating"),
        sa.UniqueConstraint("question_id", "user_id", name="uq_feedback_question_user"),
    )
    op.create_table(
        "audit_log",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        _tenant_fk(),
        sa.Column("user_id", UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("detail", JSONB, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )

    # Application role: no superuser, no BYPASSRLS. Created once per cluster.
    password = os.environ.get("GROUNDCHECK_APP_DB_PASSWORD", "groundcheck_app").replace("'", "''")
    op.execute(
        f"""
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
            CREATE ROLE {APP_ROLE} LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              PASSWORD '{password}';
          END IF;
        END
        $$;
        """
    )
    op.execute(f"GRANT CONNECT ON DATABASE {op.get_bind().engine.url.database} TO {APP_ROLE}")
    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON tenants, documents, chunks, users, sessions, "
        f"questions, feedback TO {APP_ROLE}"
    )
    # The audit log is append-only for the application.
    op.execute(f"GRANT SELECT, INSERT ON audit_log TO {APP_ROLE}")
    op.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP_ROLE}")

    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} USING (tenant_id = {TENANT_EXPR}) "
            f"WITH CHECK (tenant_id = {TENANT_EXPR})"
        )
    op.execute("ALTER TABLE tenants ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE tenants FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON tenants USING (id = {TENANT_EXPR}) "
        f"WITH CHECK (id = {TENANT_EXPR})"
    )

    op.execute(
        """
        CREATE FUNCTION gc_login_lookup(p_email text)
        RETURNS TABLE (user_id uuid, tenant_id uuid, password_hash text, role text,
                       disabled boolean)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
          SELECT id, tenant_id, password_hash, role, disabled FROM users
          WHERE email = lower(p_email)
        $$;
        """
    )
    op.execute(
        """
        CREATE FUNCTION gc_session_lookup(p_token_hash text)
        RETURNS TABLE (user_id uuid, tenant_id uuid, role text, email text,
                       expires_at timestamptz)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
          SELECT u.id, u.tenant_id, u.role, u.email, s.expires_at
          FROM sessions s JOIN users u ON u.id = s.user_id
          WHERE s.token_hash = p_token_hash AND NOT u.disabled AND s.expires_at > now()
        $$;
        """
    )
    for fn in ("gc_login_lookup(text)", "gc_session_lookup(text)"):
        op.execute(f"REVOKE ALL ON FUNCTION {fn} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {fn} TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS gc_session_lookup(text)")
    op.execute("DROP FUNCTION IF EXISTS gc_login_lookup(text)")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON tenants")
    op.execute("ALTER TABLE tenants NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE tenants DISABLE ROW LEVEL SECURITY")
    for table in ("documents", "chunks"):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    for table in ("audit_log", "feedback", "questions", "sessions", "users"):
        op.drop_table(table)
    op.drop_column("documents", "uploaded_by")
    op.drop_column("documents", "error")
    op.drop_constraint("ck_tenants_operating_point", "tenants")
    op.drop_column("tenants", "operating_point")
    op.add_column("tenants", sa.Column("alpha", sa.Float, nullable=False, server_default="0.10"))
