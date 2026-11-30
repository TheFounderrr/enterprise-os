# Tenant integrity

From `backend/`, run `python -m app.tenant_preflight` against a PostgreSQL schema at revision `0001` or later. It uses the application's database settings and a read-only, repeatable-read transaction. Use a read-only database role when running diagnostics separately from migrations.

The command prints a JSON object with one count per check. Exit status `0` means all counts are zero, `1` means at least one check found inconsistent rows, and `2` means the check could not run. Non-null references to a missing or different-company parent are counted together. The output contains no row identifiers or field values. The unknown-role count can be checked before applying the role constraint introduced in revision `0004`. See [authorization](authorization.md).

Revision `0002` adds composite unique keys on departments and users, then enforces the department and manager references on users and the department reference on projects. Revision `0003` adds composite unique keys on projects and requests. It enforces task assignee and project, request owner, document request, shift employee, notification recipient, and audit actor. Each revision checks its own links after locking the relevant tables. Resolve existing violations through a separately approved data procedure before upgrading.

The migration preserves global IDs, nullable employee and audit actor references, and the one-document-per-request and one-shift-per-employee-per-day rules. All ten foreign keys use PostgreSQL's default `NO ACTION` for parent updates and deletes. Other policies, including access to rows and the meaning of the polymorphic audit entity ID, remain in the application.

## Transaction and locking

On PostgreSQL, Alembic executes DDL transactionally. With the current Alembic environment, a single upgrade command spanning multiple revisions can run in one transaction. Revision `0002` locks departments, users and projects. Revision `0003` locks users, projects, requests, tasks, documents, shifts, notifications, and audit events in that order. The `SHARE ROW EXCLUSIVE` lock covers both child and referenced tables and prevents writes from invalidating the check before the schema changes commit. Creating unique constraints and replacing foreign keys can take stronger locks and can temporarily block readers or writers. Both directions use a five-second lock timeout, which limits waiting to acquire a lock. It does not limit scans or the total migration duration.

Schedule a maintenance window and measure runtime on a representative synthetic or approved staging dataset. On a lock timeout, investigate conflicting activity and retry after it clears. On a data violation, the migration reports only constraint names and aggregate counts. A failed migration rolls back schema changes and leaves the previous Alembic revision in place.

Downgrade from `0003` to `0002` restores the seven original single-column foreign keys before dropping the corresponding composite constraints and unique keys. The first three links remain protected. Downgrade to `0001` restores the original foreign keys for the first three links as well. Both directions preserve rows. After downgrade, new rows written under the weaker schema may prevent a subsequent upgrade. Downgrade does not repair records or replace backup and restore.

## PostgreSQL 16 regression tests

Point `ENTERPRISE_TEST_DATABASE_URL` to a disposable PostgreSQL 16 database named `enterprise_test`, then run `python -m pytest -q tests/test_tenant_integrity.py` from `backend/`. Each test uses a uniquely named schema inside that database and removes only its own schema. GitHub Actions runs the suite against its isolated PostgreSQL service.
