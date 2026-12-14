# Enterprise OS v0.5.0-preview.1 file inventory

Candidate changes relative to main at `edc468ad689716df72b0a5050e2a45fb90e139a6`. The feature baseline before release preparation is `ab5be130275ab5c290f822aff328f17ed75dc974`. This inventory includes the pending version and documentation changes. The target Alembic head is `0008`.

See the [preview notes](release-v0.5.0-preview.1.md) for migration and verification status. The [previous inventory](https://github.com/TheFounderrr/enterprise-os/blob/edc468ad689716df72b0a5050e2a45fb90e139a6/docs/release-inventory.md) records the v0.4.0 candidate.

## Modified files (39)

- `.github/workflows/ci.yml`
- `CHANGELOG.md`
- `README.md`
- `backend/Dockerfile`
- `backend/alembic/env.py`
- `backend/app/auth.py`
- `backend/app/config.py`
- `backend/app/http_security.py`
- `backend/app/mail.py`
- `backend/app/main.py`
- `backend/app/models.py`
- `backend/app/policy.py`
- `backend/app/schemas.py`
- `backend/app/security_audit.py`
- `backend/app/security_config.py`
- `backend/app/seed.py`
- `backend/app/services.py`
- `backend/requirements-test.txt`
- `backend/requirements.txt`
- `backend/tests/test_authorization.py`
- `backend/tests/test_http_security.py`
- `backend/tests/test_tenant_integrity.py`
- `backend/tests/test_workflows.py`
- `docker-compose.yml`
- `docs/architecture.md`
- `docs/release-inventory.md`
- `docs/security-ci.md`
- `frontend/Dockerfile`
- `frontend/app/layout.tsx`
- `frontend/components/data.ts`
- `frontend/components/editor.tsx`
- `frontend/components/role-dashboard.tsx`
- `frontend/components/sections.tsx`
- `frontend/components/workspace.tsx`
- `frontend/next.config.mjs`
- `frontend/package-lock.json`
- `frontend/tests/security.spec.ts`
- `frontend/tests/workspace.spec.ts`
- `scripts/ci/check_migrations.py`

## Added files (22)

- `backend/alembic/versions/0007_annual_leave.py`
- `backend/alembic/versions/0008_organization.py`
- `backend/app/annual_leave.py`
- `backend/app/database_config.py`
- `backend/app/organization.py`
- `backend/app/organization_preflight.py`
- `backend/app/passwords.py`
- `backend/tests/test_annual_leave.py`
- `backend/tests/test_hosted_provision.py`
- `backend/tests/test_migration_config.py`
- `backend/tests/test_organization.py`
- `deploy/demo/README.md`
- `deploy/demo/migrate-neon.py`
- `deploy/demo/provision_hosted.py`
- `deploy/demo/render.yaml`
- `deploy/demo/runtime-grants.sql`
- `docs/annual-leave.md`
- `docs/organization-foundation.md`
- `docs/release-v0.5.0-preview.1.md`
- `frontend/app/api/[...path]/route.ts`
- `frontend/components/organization.tsx`
- `frontend/vercel.json`
