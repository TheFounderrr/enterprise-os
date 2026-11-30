# Annual leave pilot

The pilot counts inclusive calendar days and uses January 1 through December 31 entitlement periods. A company can configure its IANA timezone for selecting the current leave year. Without a company setting, the default is `Asia/Almaty`. The dates submitted on a request are civil dates. The system splits them by calendar year and charges only on approval. Each affected year, including future years, needs an established entitlement. There is no carryover, withdrawal, cancellation, or balance reversal in this phase. These are pilot policy choices.

## Access and entitlement administration

| Actor | Own annual leave and balances | Review other people's annual requests | Establish an entitlement |
| --- | --- | --- | --- |
| Active employee, manager, or director | Yes | No | No |
| Active HR | Yes | Same company, excluding own requests | Same company, excluding self |
| Invited or deactivated account | No | No | No |

Onboard each pilot tenant with at least two active HR accounts if HR staff need to submit leave. A pending request with no other eligible HR shows that another authorized reviewer is required. Directors retain existing schedule and audit visibility and receive no review or entitlement authority.

The owner approved the HR-only entitlement write permission `leave.entitlements.establish`. HR can establish an allowance from an eligible profile. Synthetic fixtures and the development-only seed also populate explicit allowances for testing.

The administration mechanism follows these rules:

- Derive the company from the active session and resolve the employee within that company. Require a year, a whole-day allowance from 0 through 366, and a reason or source reference. Zero represents an explicit authorized allowance. An unresolved allowance remains null.
- Allow setup for an invited or active employee and prevent self-service. Verify the grant against the applicant row lock, then lock the entitlement row. Re-read recorded usage and disallow an allowance below it. Establish only absent or unresolved periods. Allowance changes and remediation of quarantined records require a separately approved process.
- Use normal CSRF and request authentication. Store a business audit entry with operator account, employee, period, old and new allowance, timestamp, reason, and request correlation. Append a corresponding security audit event containing the actor, account identifier, and request correlation. Keep free text out of notifications, schedule data, and security logs. Protect entitlement and audit write access with separate runtime and maintenance database grants.
- Configure the timezone during controlled tenant setup using a validated IANA zone. Environments must provide the zone database. Changing the timezone changes how the default current year is selected and leaves existing calendar-date allocations intact.

## HTTP contract

- `GET /api/leave/balance?year=…` returns `ESTABLISHED`, `UNRESOLVED`, or `QUARANTINED`, including recorded usage. Remaining days are null for unresolved or quarantined periods. Omitting year uses the tenant's current year.
- `GET /api/leave/preview?start=…&end=…` returns each affected period and the requested day count.
- `GET /api/leave/review-queue?before=…&limit=…` returns pending annual requests eligible for the active HR caller, newest ID first. The default page size is 25 and the maximum is 100.
- `POST /api/employees/{id}/leave-entitlements/{year}` establishes a previously absent or unresolved entitlement with JSON `{ "days": 24, "reason": "Pilot allowance approved" }`. It returns the balance with status 201. Confirmation of an existing allowance or quarantine returns 409.
- Request details include revision, authorized review history, and a flag for missing HR coverage. Request reasons stay within authorized detail. Notifications and approved schedule entries use the existing routes.
- Annual submission, resubmission, and decision support `Idempotency-Key`. Exact retries return the original result after an authorization check. Reuse with a different command payload returns 409. Annual resubmissions and decisions require the current `X-Request-Revision` from request reads. Missing or stale revisions return 409, so a decision cannot accidentally apply to a revised request.
- Existing form payloads and route names are preserved. Compatibility changes are explicit entitlement requirements, a nullable `/api/me.leave_days`, and a prohibition on switching between annual and unpaid leave during resubmission. Start a separate request to change the leave category.
- The legacy employee profile allowance remains stored for compatibility. Only year-specific entitlements affect leave accounting.

## Migration and operations

Revision 0007 adds company leave settings, request revision and quarantine metadata, and the entitlement, usage, immutable review, and idempotency tables. Reconciliation uses verified ISO date ranges from approved annual requests. It inserts usage against explicitly unresolved periods and leaves historical decisions, existing statuses, and dates intact. Pending and returned requests produce no usage. Overlapping approvals are flagged and excluded from charging, and affected periods are quarantined. An invalid approved date range quarantines balance-dependent operations for that applicant until the data is reconciled, since the affected period cannot be established. Original requests and audit history remain available under existing permissions.

Approval locks the applicant, request, active reviewer for authorization, and affected entitlement rows in ascending year order. State, dates, overlap, and remaining allowance are checked inside the transaction. Outcome, usage, history, and notification commit together. A conflicting reviewer account lock returns a retryable 409. The schedule derives from committed request state. PostgreSQL rejects updates and deletes on review rows.

Production cutover requires a read-only reconciliation report on the actual target or a sanctioned snapshot, explicit allowance evidence for every activated period, resolution of quarantine cases, and approval of migration, grants, and restore procedures. Downgrade is blocked if dropping the new schema would lose leave records, revisions, or quarantine metadata.

The runtime database role needs read access to leave settings, select and insert access to usage, reviews, and command records, and select, insert, and column-level update of `days` on entitlements. It needs sequence usage for review inserts. Withhold update, delete, and truncate on usage, reviews, and command records. Keep schema ownership and timezone maintenance outside the runtime role. Apply existing append-only security audit grants to the new event type.
