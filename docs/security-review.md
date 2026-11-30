# Security review (P10)

Reviewed 2026-12-01 against the brief's security requirements (section 7) and common web
application risks. Each item is **pass** (control in place and tested), **fixed** (a problem was
found and fixed in P10) or **risk accepted** (with the reason). Test commands:
`bash scripts/tasks.sh test` (unit, frontend), `bash scripts/tasks.sh test-integration`
(PostgreSQL), the e2e flow in frontend/e2e/.

| # | Area | Control | Status | Evidence |
|---|---|---|---|---|
| 1 | Tenant isolation | FORCED row-level security on every tenant-owned table, application role without BYPASSRLS, tenant set per transaction, explicit tenant filter in every query | pass | Leak matrix: 0 leaks in 304 attempts (evals/results/security/tenant_leak.json, docs/progress/logs/tenant-leak-test.txt); test_api.py `test_tenants_cannot_reach_each_other`, `test_row_level_security_without_the_api` |
| 2 | Tenant isolation, application bug | Retriever called with another tenant's id inside a tenant's scope returns nothing (RLS still applies) | pass | Leak matrix probe 5: 0 of 36 |
| 3 | Authentication | Argon2id passwords (minimum 12 characters); 32-byte random session tokens stored as SHA-256; expiry 12 h; logout revokes; unknown e-mails verified against a dummy hash (similar timing) | pass | test_api.py `test_login_failures_and_rate_limit`, `test_logout_revokes_the_token` |
| 4 | Authorisation | Every route except /health and /auth/login needs a session; /admin/* needs the admin role | pass | test_api.py `test_every_route_needs_a_session` (all routes enumerated), `test_members_cannot_use_admin_routes` |
| 5 | Rate limits | Login: 10 per 15 min per address and per e-mail; ask: 30 per minute per user (Redis, fixed window) | pass | test_api.py `test_login_failures_and_rate_limit`, `test_ask_rate_limit_and_question_length` |
| 6 | Uploads | Size limit 10 MB (413), type decided by content not name (415 for other bytes), empty file 422, duplicate 409; parsing in the worker, failures recorded on the document | pass | test_api.py `test_upload_checks` |
| 7 | Prompt injection (R14) | Passages wrapped and neutralised, system prompt says passages are data (GEN-2); pattern screen removes instruction-like sentences and records them in the trace | pass (with limits, item 8) | Attack success: no defences 6/20, GEN-2 0/20, GEN-2 + screen 0/20; screen removed text from 0 of 685 SQuAD calibration passages and 0 of 36 demo passages (evals/results/security/injection.json, docs/progress/logs/injection-eval.txt); unit tests backend/tests/unit/test_injection.py, test_decide.py |
| 8 | Prompt injection, residual | 20 author-drafted attacks on one 3B model are a small test; the screen flagged 9 of 20; rephrased or indirect attacks can pass the screen; model output is shown as text only and can trigger no action (no tools) | risk accepted | Same files; docs/limitations.md |
| 9 | Cross-site scripting | React renders document and model text as text; Content-Security-Policy `script-src 'self'`, no inline script; API responses `default-src 'none'` | pass | AnswerView.test.tsx `renders hostile text ... as text`; headers checked on the running stack (frontend/nginx/default.conf) |
| 10 | Cross-site request forgery | Bearer token in sessionStorage, no cookies; no CORS opened (one origin through the proxy) | pass | frontend/src/api/types.ts, backend has no CORS middleware |
| 11 | SQL injection | SQLAlchemy with bound parameters everywhere; migrations build DDL only from constants | pass | ruff S608 enabled (per-file exception only for migrations, with reason in pyproject.toml) |
| 12 | Security headers | nosniff, X-Frame-Options DENY, no-referrer, CSP, Cache-Control no-store on the API; API docs pages disabled | pass | api/app.py middleware; nginx/default.conf |
| 13 | Secrets | No secrets in the repository; .env gitignored, .env.example has placeholders; database passwords from the environment; demo users' passwords from the environment, never arguments | pass | gitleaks: no leaks in 56 commits and in uncommitted changes (docs/progress/logs/gitleaks.txt); gitleaks in CI (.github/workflows/ci.yml) |
| 14 | Dependencies (Python) | pip-audit over uv.lock | fixed | python-dotenv 1.0.1 (PYSEC-2026-2270), pinned by rag-fact-checker via lettucedetect, overridden to 1.2.4; rerun: no known vulnerabilities (docs/progress/logs/pip-audit.txt) |
| 15 | Dependencies (PyTorch) | torch 2.15.0+cpu comes from download.pytorch.org and cannot be checked by pip-audit | risk accepted | Used only on the CPU for the claim-label model with local, sha256-pinned weights; no untrusted model files are loaded |
| 16 | Dependencies (JavaScript) | npm audit | pass | 0 vulnerabilities, production and all (docs/progress/logs/npm-audit.txt) |
| 17 | Containers | API, worker and seed run as uid 10001, web as the unprivileged nginx user; all with no-new-privileges and all capabilities dropped; ports bound to 127.0.0.1; base images pinned by digest | pass | backend/Dockerfile, frontend/Dockerfile, infra/docker-compose.yml; `id` in the api container: uid=10001 |
| 18 | Database privileges | Application role: no superuser, no BYPASSRLS, no CREATEDB/CREATEROLE; audit log is insert-only for it | pass | backend/alembic/versions/0002_auth_rls_traces.py; test_api.py RLS test |
| 19 | Login lookup function | `gc_login_lookup` (SECURITY DEFINER) returns a user's password hash to the application role for any e-mail, because login happens before the tenant is known | risk accepted | Only the application role may call it; hashes are Argon2id; an attacker who can run SQL as the application role could read hashes of all tenants. Alternative (a separate auth service or database) is out of scope for a prototype |
| 20 | User enumeration | Admins creating a user learn whether an e-mail already exists anywhere (409) | risk accepted | Admin-only; needed to keep e-mails unique; login itself answers the same way for unknown e-mails and wrong passwords |
| 21 | Audit trail | Uploads, deletions, setting changes, user creation and command-line actions are logged; the application cannot update or delete audit rows | pass | test_api.py `test_settings_change_is_audited` |
| 22 | Data retention | Traces store questions and answers per tenant, without expiry | risk accepted | Prototype; documented in docs/limitations.md; deletion of a workspace cascades |
| 23 | Denial of service | Question length 1000, upload 10 MB, ask rate limit, generator request timeout 60 s, memory guard aborts model steps below 0.4 GiB free | pass (single machine) | test_api.py; groundcheck/runtime/memory.py |
| 24 | Signed webhooks | Not used: the application sends and receives no webhooks | not applicable | |
| 25 | Ollama | Runs on the host, reached at host.docker.internal; not exposed by the stack | risk accepted | Ollama's own API has no authentication; keep it bound to the local machine |
