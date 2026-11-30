# v0.4.0 candidate file inventory

Baseline: `b2b99f4b6db3254f7f9802c61af7d916cc8e806f`. This snapshot covers publication candidates on the local security branch.

## Modified tracked paths

- `.env.example`
- `.github/workflows/ci.yml`
- `.gitignore`
- `CHANGELOG.md`
- `README.md`
- `backend/Dockerfile`
- `backend/app/auth.py`
- `backend/app/config.py`
- `backend/app/main.py`
- `backend/app/models.py`
- `backend/app/policy.py`
- `backend/app/schemas.py`
- `backend/app/seed.py`
- `backend/app/services.py`
- `backend/requirements.txt`
- `backend/tests/test_workflows.py`
- `docker-compose.yml`
- `frontend/app/layout.tsx`
- `frontend/components/data.ts`
- `frontend/components/editor.tsx`
- `frontend/components/sections.tsx`
- `frontend/components/workspace.tsx`
- `frontend/playwright.config.ts`
- `frontend/tests/workspace.spec.ts`
- `scripts/backend.ps1`
- `scripts/enterprise-os.ps1`

## New, untracked paths

- `.gitattributes`
- `.github/dependabot.yml`
- `.github/semgrep.yml`
- `backend/alembic/versions/0002_tenant_integrity.py`
- `backend/alembic/versions/0003_complete_tenant_integrity.py`
- `backend/alembic/versions/0004_known_user_roles.py`
- `backend/alembic/versions/0005_identity_lifecycle.py`
- `backend/alembic/versions/0006_document_security.py`
- `backend/app/documents.py`
- `backend/app/http_security.py`
- `backend/app/identity.py`
- `backend/app/mail.py`
- `backend/app/provision.py`
- `backend/app/security_audit.py`
- `backend/app/security_config.py`
- `backend/app/security_retention.py`
- `backend/app/tenant_preflight.py`
- `backend/tests/conftest.py`
- `backend/tests/test_authorization.py`
- `backend/tests/test_database_permissions.py`
- `backend/tests/test_document_security.py`
- `backend/tests/test_http_security.py`
- `backend/tests/test_identity_lifecycle.py`
- `backend/tests/test_tenant_integrity.py`
- `docs/authorization.md`
- `docs/document-security.md`
- `docs/identity-lifecycle.md`
- `docs/production-readiness.md`
- `docs/production-security.md`
- `docs/release-inventory.md`
- `docs/release-v0.4.0.md`
- `docs/security-ci.md`
- `docs/tenant-integrity.md`
- `frontend/middleware.ts`
- `frontend/tests/ci-reporter.ts`
- `frontend/tests/security.spec.ts`
- `scripts/ci/check_migrations.py`
- `scripts/ci/check_secret_policy.py`
- `scripts/ci/clamav_smoke.py`
- `scripts/ci/install-tool.sh`
- `scripts/ci/static_analysis.py`
