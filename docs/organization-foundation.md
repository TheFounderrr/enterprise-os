# Organization foundation

Department hierarchy is an organization view. Project access still uses the existing department assignment and task scopes. Task and schedule access still use direct reporting lines. Department leadership, employment records, transfers, and rehire are deferred.

## Permissions

| Action | Director | HR | Manager | Employee |
| --- | --- | --- | --- | --- |
| View chart and directory | Tenant | Tenant | Own and direct-report context | Own profile and minimal department |
| Create root and edit metadata | Yes | Yes | — | — |
| Create child, preview or apply move, archive | Yes | — | — | — |

Existing protected-account rules and leave permissions continue to apply. Manager and employee organization responses omit parent edges and unrelated manager references. The legacy flat department lookup remains available to its existing callers.

## API

- `GET /api/organization/chart` and `GET /api/organization/departments` return a bounded level of children with `parent_id`, `after`, and `limit`. The department endpoint accepts `include_archived`. Restricted callers receive only scoped department names and IDs. Cursors use ascending ID and are generated from visible matches.
- `POST /api/organization/departments` creates a root or child. `PATCH /api/organization/departments/{id}` updates name and description with the expected revision.
- `POST /api/organization/departments/{id}/preview` returns structural blockers. The corresponding `/structure` command rechecks revision and dependencies under lock. Both accept `action`, `revision`, and optional `parent_id`. Moves and archives take effect immediately.
- `GET /api/directory` accepts `q`, `department_id`, `working_status`, `after`, and `limit`. Profile lookup uses `GET /api/directory/{id}`. `GET /api/organization/directory-departments` supplies scoped filter options.
- Mutations use the existing CSRF and role guards. Invisible objects return 404, conflicts return 409, and invalid fields receive sanitized validation responses.

## Data and migration

Revision `0008` keeps existing department IDs, adds a composite tenant and parent FK, and records current metadata, revision, archive time, and legacy provenance. Parent changes have their own tenant-scoped records with actor, revision, and effective time. Imported departments are observed roots. Migration creates no historical parent periods. New records preserve initial placement and subsequent changes.

Names are normalized by collapsing whitespace, applying Unicode NFKC, and case folding. An active sibling or root name is unique at the database index. Archived names may be reused. Archive preserves the department ID and is blocked by active children, active or invited accounts, and any project reference. Projects have no explicit closed lifecycle flag, so every project reference is treated as a dependency.

Before a legacy upgrade, run `python -m app.organization_preflight` from `backend/` against an approved PostgreSQL snapshot at revision `0007` using read-only credentials. The report contains counts for normalized names, manager cycles, inactive or incompatible managers, inconsistent references, unassigned accounts, and blank titles. Duplicate or empty normalized roots abort the migration. Other existing observations are preserved for review. Downgrade refuses to discard new history, revised metadata, or archival state.

## Concurrency

PostgreSQL uses a transaction advisory lock keyed by namespace `681113` and tenant ID. A conflicting write receives a retryable 409. Organization commands, employee creation/edit/deactivation, and project creation acquire it before graph reads or target locks. The actor is rechecked under a shared row lock. The command then validates the graph and writes metadata, history, and audit together. Invitation delivery runs after commit.

Leave transactions retain their applicant-first and request-second lock order. They do not acquire the organization advisory lock. Department topology is excluded from leave authorization. SQLite exercises API behavior and constraints. PostgreSQL provides the concurrency guarantee.
