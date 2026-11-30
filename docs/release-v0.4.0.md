# Enterprise OS v0.4.0 publication draft

## Repository metadata

Suggested description: Russian-language team workspace for projects, tasks, scheduling and HR, with tenant isolation and role-based access.

Suggested topics: `typescript`, `nextjs`, `python`, `fastapi`, `postgresql`, `multi-tenant`, `rbac`, `hr-management`.

## Pull request draft

**Enterprise OS v0.4.0 Security release candidate**

This change adds tenant isolation and PostgreSQL constraints, centralized role checks, invitations and session revocation, session-bound CSRF protection, production configuration validation, private document storage and an auditable retention workflow. It adds CI checks for the backend, migrations, frontend, real scanner integration, dependencies, source, secrets and containers.

Review tenant isolation and document visibility alongside migration and rollback behavior. Alembic upgrades through revision `0006`. Legacy attachments are preserved and quarantined. Production deployment requires independently verified infrastructure. Production medical uploads remain disabled.

The local verification results accompany the engineering audit. Require successful hosted results for all seven jobs in the [CI guide](security-ci.md) before merging. Apply the documented solo-maintainer branch protection manually once the check contexts are visible.

## Proposed commit structure

1. Tenant boundaries, database integrity, RBAC and identity lifecycle through migration `0005`.
2. Production request protection, document isolation and audit lifecycle through migration `0006`.
3. CI gates, tool pins, scanner and database-permission tests.
4. Candidate metadata, release notes and production readiness documentation.

Review these groups for buildability before staging. Where edits to the same file cannot be separated safely, prefer a single reviewable security release commit.

## Draft release notes

**Enterprise OS v0.4.0 Security**

- Company data is scoped through tenant-aware authorization and composite database constraints.
- Role checks, account activation, invitations and session revocation protect employee workflows.
- Session-bound CSRF, production configuration validation, HTTP limits and security headers protect API requests.
- Medical attachments use tenant-bound private storage. Existing attachments are quarantined, and production uploads stay disabled.
- Security events are recorded separately from business history, with restricted access and operator-managed retention.
- CI adds PostgreSQL 16 migration and permissions checks, browser and scanner coverage, dependency audits, static analysis, secret detection and image scanning.

Upgrade a disposable copy of the existing database first. Confirm Alembic reaches `0006` and verify backups before any deployment. The production cookie change requires a fresh sign-in. Legacy attachments remain quarantined. The existing replacement flow applies to returned requests in environments where uploads are allowed.

If rollback is needed, follow the restricted downgrade procedures. Once audit or document lifecycle data exists, prefer an app version compatible with the existing schema or a restore from a verified backup under an approved recovery plan. A restore can omit writes made after the snapshot. Keep the upload gate in place throughout.

Publication does not replace the [production readiness gate](production-readiness.md).
