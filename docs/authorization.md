# Tenant authorization and RBAC

Next.js forwards same-origin requests to FastAPI. FastAPI resolves the session cookie by its hashed identifier, checks purpose and expiration, and loads the account from PostgreSQL. A request-scoped `TenantContext` captures user ID, company ID, validated role, department ID and the internal session identifier. The company comes exclusively from the loaded account. Client-provided company IDs have no effect. Context construction is the extension point for future account-status checks. Session identifiers and the ORM account are excluded from the context's representation.

`auth.guard` checks the route's action against `policy.PERMISSIONS`. Unknown roles and unlisted actions are denied. `policy.scoped` requires a tenant context and adds the company predicate. `policy.visible` applies object scopes and denies models without explicit visibility rules. Business operations apply both checks. Internal queries that need a wider company scope, such as resolving the current user's manager or notifying HR, are company-scoped and do not expose unrestricted lists.

## Role-permission matrix

“Team” means the manager and direct reports. “Own” means the authenticated account. “Visible” means the role-specific scope in the preceding read row.

| Domain and action | DIRECTOR | HR | MANAGER | EMPLOYEE |
|---|---|---|---|---|
| Own profile, read and update phone | Own | Own | Own | Own |
| Change password | Own | Own | Own | Own |
| Departments, list | Company | Company | Company | Company |
| Departments, create | Company | Company | Denied | Denied |
| Employees, list and search source | Company | Company | Team | Own |
| Employees, create | Company, may assign HR | Company, may assign manager or employee | Denied | Denied |
| Employee edit form and update | Company, excluding directors and self | Company, excluding directors, HR and self | Denied | Denied |
| Replace or cancel invitation, deactivate account | Same protected targets as employee edit | Same protected targets as employee edit | Denied | Denied |
| Projects, list and detail | Company | Company | Own department or a team task | Own department or an own task |
| Projects, create | Company department | Denied | Denied | Denied |
| Tasks, list and detail | Company | Company | Team | Own |
| Tasks, create | Company assignee and project | Denied | Team assignee and visible project | Denied |
| Tasks, change status | Visible | Denied | Visible | Own, excluding cancellation and changes to cancelled tasks |
| Tasks, comment and read task history | Visible | Visible | Visible | Own |
| Requests, list, detail and history | Own | Company | Own | Own |
| Requests, submit and resubmit | Own | Own | Own | Own |
| Requests, decide | Denied | Company, excluding own | Denied | Denied |
| Documents, presence and download | Own request | Company request | Own request | Own request |
| Shifts and calendar, read | Company | Company | Team | Own |
| Shifts, assign | Company | Company | Team | Denied |
| Notifications, list, mark read and generate deadline reminders | Own | Own | Own | Own |
| Dashboard, reports and aggregates | Company operations and aggregate pending requests | Company HR view | Team view | Own view |

Resubmission additionally requires a returned request of the same kind. A manager or employee sees other people's absences only within their calendar scope and without the absence kind. The director and HR can see absence kinds within their existing calendar scope. A project detail independently filters its nested tasks. An audit history entry is exposed only through a visible task or request. The director's dashboard separately displays a restricted set of operational event metadata. There is no general audit or search endpoint. The frontend searches already scoped list results.

The current product policy lets the director see company-wide pending counts and calendar absence kinds while request details and medical documents remain owner/HR-only. HR can comment on visible tasks while status changes are reserved for the existing task workflow roles. These policies are preserved and should be reviewed explicitly if product requirements change.

## HTTP semantics

- `401` means the business endpoint lacks a valid login session.
- `403` means the session belongs to an unsupported role or the actor lacks permission for the action, including protected same-company targets. A role-based denial occurs before object lookup and has the same response regardless of the supplied ID.
- `404` means the permitted action did not find an object within its scope. Cross-company objects and nonexistent objects use the same status.

Login, logout, recovery, reset and health have their own contracts. Logout remains idempotent. Unsupported accounts receive no new login session and cannot use a legacy login session for business operations. Password reset retains the existing invalid-link response semantics.

## Constraints and migration

Revisions `0002` and `0003` protect the existing ten tenant relationships. Revision `0004` checks historical role values, then adds `ck_users_known_role`. PostgreSQL locks `users` before counting invalid roles and retains the locks through the transactional DDL boundary. An invalid value aborts migration with an aggregate count. Existing roles are preserved. Downgrading to `0003` removes only the role CHECK. Runtime checks continue to reject unknown roles. The five-second lock timeout limits acquisition waits, while scans and lock hold time depend on data volume.

## Tests and limits

The PostgreSQL suite uses two synthetic companies, all four roles, and independent temporary schemas. Tests cover action permissions, scoped lists and the search inputs they supply, aggregates, nested tasks and history, calendar visibility, document access, notifications, related-object mutations and historical role validation. Unknown-role behavior is exercised on revision `0003` independently of the role CHECK, before testing the upgrade and downgrade. The existing PostgreSQL CI job runs the suite with the workflow and tenant integrity tests.

Database row visibility is still enforced by application policy. Account activation, invitations and role-change session revocation are covered by the [identity lifecycle](identity-lifecycle.md). PostgreSQL RLS and separate security audit logging are outside this phase. The polymorphic audit entity identifier is still enforced through application scoping. Production migration lock duration has not been measured with representative data.
