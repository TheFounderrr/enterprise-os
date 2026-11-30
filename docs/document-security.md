# Medical documents and security audit

## Access and storage

Medical attachments are classified as `MEDICAL`. The tenant, owner and business purpose come from the tenant-bound sick-leave request. The request owner may submit or replace an attachment through the existing create or returned-request flow. Only the owner and same-tenant HR may read document status or download available content. Director and manager roles grant no additional access to medical documents. General listings never include filenames, storage identifiers, or document status.

PostgreSQL stores metadata in `documents` and bytes in a private `document_content` table keyed by the tenant and server-generated document ID. A composite foreign key prevents detached or cross-tenant payloads. Upload, replacement, deletion and their audit events commit in a single transaction. There is no public path, object URL, or application-managed file store. The framework closes multipart spools. Use a restricted process account and a private temporary directory or tmpfs. The production 1 MiB request limit stays below the multipart disk-spooling threshold.

Production storage requires encryption for the database volume, WAL, replicas, snapshots and backups, with keys managed separately from application credentials. Confirm key rotation, recovery and least-privilege access before enabling uploads. This patch does not configure or verify encryption at rest.

## Uploads and delivery

Local uploads accept structurally validated PDF, JPEG and PNG under the existing 10 MiB attachment and 11 MiB multipart limits. The parser rejects encrypted PDFs, PDFs outside 1–250 pages, and images over 20 megapixels or with multiple frames. The application ignores the supplied filename. TIFF, SVG, archives, and other formats are outside the allowlist. These checks do not sanitize active document content.

Bytes remain private while validation and a synchronous ClamAV `INSTREAM` scan run. Only an explicit clean verdict makes a document `AVAILABLE`. A rejection or scanner error commits the audit outcome and discards the submitted bytes. Legacy attachments are migrated as `QUARANTINED` and cannot be downloaded. There is no automatic release of legacy files. The authorized replacement workflow can replace an attachment on a returned request. A retained deletion tombstone is `DELETED`.

To exercise local uploads with real screening, configure a maintained `clamd` daemon on loopback and set `CLAMD_LOCAL_PORT` for the API process. Restrict the daemon to local access, maintain current signatures and configure scanning and stream limits for the supported file sizes. Review scanner behavior for limit violations. The API returns 503 when scanning is unavailable. Production medical uploads remain disabled independently of scanner settings. Verify the scanner, parser resource limits, encrypted storage, protected backups and deployment controls before changing that gate.

The authorized endpoint serves complete attachments under a generic filename using the validated content type, `nosniff` and `no-store`. It commits the access event before sending bytes. The event records authorization to deliver, because the server cannot confirm that the client finished the download. Missing, deleted, quarantined and out-of-scope documents return the same 404.

## Audit records

The `security_events` table records UTC timestamps, a server-generated correlation ID, structured event and outcome types, and tenant, actor and target IDs where applicable. The schema provides no free-text metadata field. Credential failures are recorded without email, IP, or account identifiers after existing login throttling. Anonymous traffic rejected by CSRF, missing authentication, or throttling does not generate database audit rows. Authenticated RBAC and document denials are recorded. Apply edge rate limits for high-volume authenticated traffic.

The director-only `GET /api/security/audit` endpoint returns account and security administration events for the caller's tenant. It excludes document activity and unattributed events. A cursor in `next_before` and a limit of 1–100 support pagination. A restricted database security operator may review the complete audit table. There are no application endpoints to modify or delete audit rows. PostgreSQL rejects updates through a trigger. The table owner and database administrators can change protection or delete records, so this is not tamper-proof logging.

Give the API runtime role only the required SELECT and INSERT permissions on `security_events` and sequence usage. Do not grant it UPDATE, DELETE, TRUNCATE, table ownership, or trigger administration. Use distinct migration and retention credentials. For stronger assurance, export to independently restricted storage under the organization's approved policy. Test actual grants in staging.

Successful audited mutations and required audit events share one database transaction. Downloads wait for the audit commit. If a required audit write fails, the operation fails and its transaction is rolled back. A service error during a failure-path audit may mask the original denial. Existing request and task history remains in its business history table.

## Retention and upgrade

The manual retention command defaults to 365 days for documents and audit records. This is a technical default. Decide the policy with the responsible data owner and pass the chosen value via `--days`. No automatic deletion job runs. Document cleanup applies to approved or rejected requests after both request and attachment are past the cutoff. It removes payloads, retains metadata tombstones and records deletion. Audit cleanup requires an explicit company scope or `--unattributed`. Dry runs report the bounded batch count. Re-running document retention on the same batch is safe. Existing backups and database storage pages follow separate expiration and disposal policies.

```text
python -m app.security_retention documents --company 42 --days 365
python -m app.security_retention audit --company 42 --days 365 --limit 100
python -m app.security_retention audit --unattributed --days 365
```

Use `--apply` only with the approved scope and after reviewing the dry run. Foreign keys prevent orphaned payloads under normal writes. In-flight application uploads create no durable staging objects. Restrict framework temporary storage and review system cleanup for abnormal shutdowns.

Alembic `0006` moves legacy bytes transactionally without discarding them. Plan for a maintenance window and capacity for the copy and WAL. Downgrade is blocked if audit rows or changed lifecycle state would be lost. A permitted downgrade restores the old byte column and removes quarantine protection, so run it only offline with explicitly controlled application access.

Run `python -m pytest -q`, PostgreSQL 16 migration tests including `alembic check`, and the browser suite using synthetic documents only. In staging, verify ClamAV with approved test fixtures, verify the runtime database grants and configured retention, and repeat the Phase 5 HTTPS edge checks. [ClamAV protocol](https://docs.clamav.net/manual/Usage/ClamdProtocol.html)
