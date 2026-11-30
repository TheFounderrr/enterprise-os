# Production readiness gate

Repository publication and deployment are separate decisions. Every item below is pending for the actual environment. Production medical uploads remain disabled.

| Control | Evidence to collect in staging before rollout |
| --- | --- |
| HTTPS edge and certificates | Verify hostname and chain, redirects, HTTPS HSTS, and direct private routing of API traffic through the edge. |
| Trusted proxies | Verify upstream network restrictions and exact Host allowlisting. Confirm the edge replaces forwarding headers and the API rejects spoofed metadata. |
| PostgreSQL TLS and grants | Confirm certificate verification with the real database CA and verify migration, runtime and retention permissions using their actual accounts. |
| Storage and backups | Verify encryption of database storage, WAL, replicas and backups. Test key access and a restore in an isolated environment. |
| SMTP | Verify authenticated STARTTLS and delivery to a controlled staging mailbox. Confirm message and error handling avoid credential disclosure. |
| ClamAV | Verify signed signature updates, alerting for stale signatures and outages, and the clean and harmless detection checks. Keep production uploads disabled while these controls are evaluated. |
| Secret management | Verify managed injection, access restrictions, and rotation for signing, database and SMTP secrets. |
| Logs and monitoring | Verify redaction across proxy, API, database and monitoring layers, including headers, cookies, bodies and URL fragments. |
| Rollback | Exercise rollback with a synthetic snapshot and the intended database version. Confirm recovery time and preserve audits recorded after upgrade. |
| Medical upload gate | Verify the production API rejects creation and resubmission with attachments before scanning or storing bytes. |

Use the [production security guide](production-security.md), [document security guide](document-security.md), and [CI guide](security-ci.md) as the deployment references.
