# Educational preview runbook

This separate environment serves synthetic data only. Browser requests go to one exact Vercel HTTPS origin. The server-side Next route authenticates to the fixed Render HTTPS hostname using a dedicated random bearer credential. Render and Neon remain publicly addressable. The credential is not sent to the browser. Use one production Vercel deployment with no preview access to demo credentials. Leave the existing production and Oracle staging profiles separate.

## Preconditions and configuration

- Have an eligible, authorized operator verify account acceptance, Hobby personal non-commercial use, the free Render and Neon allocations, and Brevo Free sender approval. Stop if a card, paid feature or trial is required. Registration, provisioning and publication require separate owner authorization.
- Vercel root is `frontend`. Set `DEMO_PROXY=1` at build and runtime, `DEMO_ORIGIN` to the exact canonical HTTPS URL, `DEMO_BACKEND` to the fixed HTTPS Render origin, and `DEMO_EDGE_KEY` to a generated 32-byte hex value. Keep the key server-side. Vercel provides `VERCEL` and `X-Vercel-Forwarded-For`. Before opening access, prove the provider replaces the latter with a single trusted client IP even when the incoming request sets a conflicting value.
- Use the Render manifest as a template for a manually configured free Docker service. Use TCP health at the provider and test application readiness through the authenticated edge. Set `APP_ORIGIN` and `ALLOWED_ORIGINS` to the one Vercel HTTPS URL, `TRUSTED_HOSTS` to the exact Vercel and Render hostnames, separated by a comma. Use a separate 32-byte hex `CSRF_SECRET` and the same `DEMO_EDGE_KEY` as Vercel. Keep application access logging off. Audit provider logs for cookie, header and URL redaction before use.
- Set `DEMO_MAIL_KEY` to a dedicated Brevo transactional API key, `DEMO_MAIL_SENDER` to an approved sender, and `DEMO_MAIL_RECIPIENTS` to at most ten comma-separated controlled mailbox aliases. Confirm the displayed sender and delivery to a controlled alias before handing out login access. Brevo may temporarily substitute a `brevosend.com` sender for addresses without an authenticated domain. Confirm that the account can deliver using a sender the operator already controls, within the free plan. The HTTP transport uses verified TLS and refuses redirects. The relay can see invitation links, so restrict account access and rotate its key after the demo.
- Create a new Neon Free PostgreSQL 16 project. Use the direct hostname and trusted CA with `postgresql+psycopg` and `sslmode=verify-full` (use `sslrootcert=system` if supported by the exact client image). Verify wrong CA/hostname failures. Allocate separate strong migrator and non-owner runtime credentials. Use the migrator for Alembic, then verify head `0008` and grant only application CRUD and sequence privileges, readiness reads and append-only security/history access as documented in the repository. Test denial of DDL, audit mutation and truncation. Keep migration credentials out of Render and Vercel. Keep the original database entirely separate.

## Promotion and acceptance

1. Review all changes, then require the seven existing GitHub checks on an explicitly approved deployment SHA. Disable provider automatic deployment and verify deployed checksums/commit metadata. Do not share the canonical URL until the operator has accepted the risks of public origins and the hosted acceptance tests pass.
2. Run Alembic once from an approved operator environment with the isolated migration URL. Verify schema head and role privileges before starting the runtime.
3. Verify direct Render calls with no edge credential are denied. Check host rejection, forwarded-header replacement, CSRF failure, session expiry/revocation, multiple Set-Cookie preservation, CSP hydration, no-store, malformed and oversized bodies, and refusal of sick requests and attachments. Exercise login throttling, concurrent and cold requests, DB quota and readiness. Existing DB-backed identity throttles and a 1 MiB request limit apply. Measure the 20-second upstream deadline against Render/Neon combined cold start. Avoid retrying mutations automatically.
4. Run `python -m app.provision` from a trusted backend checkout using demo settings and the separate operator database credential. Use `--company`, `--director` and `--email` for the synthetic director and a controlled alias. Invite two synthetic HR reviewers, one manager and one employee using approved aliases. Create departments, a task and project, shifts and annual entitlements through normal API/UI actions. Run cross-year leave submission, return, resubmission and approval. Check notifications and legitimate security audit entries. Send instructor access privately and set an end date.
5. Before updates, take an encrypted PostgreSQL custom-format logical backup and rehearse restore into a separate isolated database with recreated roles and grants. Keep earlier verified builds. Roll back images only when their expected migration head matches. Otherwise preserve current audit evidence and rehearse a coordinated restore or forward repair. Neon short restore history complements independent encrypted backups.
6. On expiry, disable deployment access and invites, revoke accounts, rotate credentials and follow owner-approved audit retention and resource removal. Replacing a synthetic database is a separate operator action.

## Database grants and recovery

Use a fresh, dedicated database. The migration login owns the schema and tables. The runtime login must have no membership in the owner role or any role that can create databases or roles. Check inherited privileges on Neon before relying on a login created in the dashboard. Use the operator connection to apply the following grants after migration, with `demo_runtime` replaced by the actual runtime role.

```sql
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO demo_runtime;
GRANT SELECT ON alembic_version, companies, documents, document_content TO demo_runtime;
GRANT SELECT, INSERT, UPDATE ON leave_settings, departments, users, projects, tasks,
    requests, leave_entitlements, leave_usage, shifts, notifications TO demo_runtime;
GRANT SELECT, INSERT, UPDATE, DELETE ON sessions, invitations, login_attempts TO demo_runtime;
GRANT SELECT, INSERT ON security_events, audit_events, department_parent_changes,
    leave_reviews, leave_commands TO demo_runtime;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO demo_runtime;
```

Exercise every demo workflow under the runtime login, including activation and leave approval. Check `pg_stat_ssl` for the runtime connection and test rejection with the wrong hostname and trust root. Before selecting a hosted endpoint, confirm PostgreSQL 16 is offered on the free plan. Store passwords outside command arguments, shell history and repository files.

Use `pg_dump -Fc --no-owner --no-privileges` under the isolated maintenance credential. Encrypt the dump on the operator machine with a trusted tool and an operator-held key before transfer, verify the encrypted file's checksum, and keep a second encrypted copy. Restore with `pg_restore --exit-on-error --no-owner --no-privileges` into a separate empty database. Reapply role grants, verify head `0008`, and test login, audit permissions and a leave approval before accepting the restore. Pause the API before replacing a database or switching credentials.

## Capacity and integration checks

- Keep one Render worker. The application admits up to 16 authenticated edge requests, including at most two requests on routes that can run Argon2. Excess requests receive 503 before work starts. The database pool allows two connections with zero overflow, a three-second pool wait and a five-second connection timeout. Argon2 uses 64 MiB per operation with the existing parameters. Measure real process memory and authentication latency, including the parallel workspace queries after sign-in, on the 512 MB instance.
- Warm the service manually via a read-only request shortly before the demo. The Vercel route requests an overall 30-second function limit. The edge returns 504 when its 20-second upstream deadline expires before response headers. A timed-out mutation may still have committed. Check state before resubmitting and reuse the original idempotency key where supported. No automatic mutation retry is configured.
- Check delivery to approved aliases and inspect received messages for link rewriting. Keep tokens in URL fragments, use plain-text delivery and disable link tracking where available. If delivery exposes tokens to an additional tracking service, stop that flow pending owner review. Keep hosted logs free of request bodies, URL fragments, and credential headers.
- To rotate the edge secret, pause access, replace it on Render and Vercel, deploy both verified builds, and test that the retired key is rejected before reopening access. Copy no credentials into screenshots or deployment notes.

## README draft

**Live demo — pending verification.** Educational preview with synthetic data. Instructor access is delivered privately after hosted checks pass. Demo services may sleep between sessions.

## Residual risks

Public network traffic can still consume hosted quotas before the application rejects it. An exposed edge key would allow origin impersonation and requires rotation on both providers. Neon is protected by TLS and credentials and remains publicly reachable. Neither the free service quotas nor email delivery provide an availability guarantee. Hosted acceptance and provider eligibility remain prerequisites.
