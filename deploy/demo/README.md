# Educational preview runbook

**Existing v0.6 demo upgrades** — use the [update and acceptance checklist](update-v0.6.md). Skip all provisioning and initial migration steps below.

This separate environment serves synthetic data only. Browser requests go to one exact Vercel HTTPS origin. The server-side Next route authenticates to the fixed Render HTTPS hostname using a dedicated random bearer credential. Render and Neon remain publicly addressable. The credential is not sent to the browser. Use one production Vercel deployment with no preview access to demo credentials. Leave the existing production and Oracle staging profiles separate.

## Preconditions and configuration

- Have an eligible, authorized operator verify account acceptance, Hobby personal non-commercial use, the free Render and Neon allocations, and Brevo Free sender approval. Stop if a card, paid feature or trial is required. Registration, provisioning and publication require separate owner authorization.
- Vercel root is `frontend`. Set `DEMO_PROXY=1` at build and runtime, `DEMO_ORIGIN` to the exact canonical HTTPS URL, `DEMO_BACKEND` to the fixed HTTPS Render origin, and `DEMO_EDGE_KEY` to a generated 32-byte hex value. Keep the key server-side. Vercel provides `VERCEL` and `X-Vercel-Forwarded-For`. Before opening access, prove the provider replaces the latter with a single trusted client IP even when the incoming request sets a conflicting value.
- Use the Render manifest as a template for a manually configured free Docker service. Use TCP health at the provider and test application readiness through the authenticated edge. Set `APP_ORIGIN` and `ALLOWED_ORIGINS` to the one Vercel HTTPS URL, `TRUSTED_HOSTS` to the exact Vercel and Render hostnames, separated by a comma. Use a separate 32-byte hex `CSRF_SECRET` and the same `DEMO_EDGE_KEY` as Vercel. Keep application access logging off. Audit provider logs for cookie, header and URL redaction before use.
- Set `DEMO_MAIL_KEY` to a dedicated Brevo transactional API key, `DEMO_MAIL_SENDER` to an approved sender, and `DEMO_MAIL_RECIPIENTS` to at most ten comma-separated controlled mailbox aliases. Confirm the displayed sender and delivery to a controlled alias before handing out login access. Brevo may temporarily substitute a `brevosend.com` sender for addresses without an authenticated domain. Confirm that the account can deliver using a sender the operator already controls, within the free plan. The HTTP transport uses verified TLS and refuses redirects. The relay can see invitation links, so restrict account access and rotate its key after the demo.
- Create a new Neon Free PostgreSQL 16 project. Use the direct hostname and trusted CA with `postgresql+psycopg`, `sslmode=verify-full` and `channel_binding=require`. The demo engine supplies its pinned Certifi bundle and disallows URL overrides. Verify wrong CA/hostname failures. Allocate separate strong migrator and non-owner runtime credentials. Use the migrator for Alembic, then verify head `0008` and grant only application CRUD and sequence privileges, readiness reads and append-only security/history access as documented in the repository. Test denial of DDL, audit mutation and truncation. Keep migration credentials out of Render and Vercel. Keep the original database entirely separate.

## Promotion and acceptance

1. Review all changes, then require the seven existing GitHub checks on an explicitly approved deployment SHA. Disable provider automatic deployment and verify deployed checksums/commit metadata. Do not share the canonical URL until the operator has accepted the risks of public origins and the hosted acceptance tests pass.
2. Run Alembic once from an approved operator environment with the isolated migration URL. Verify schema head and role privileges before starting the runtime.
3. Verify direct Render calls with no edge credential are denied. Check host rejection, forwarded-header replacement, CSRF failure, session expiry/revocation, multiple Set-Cookie preservation, CSP hydration, no-store, malformed and oversized bodies, and refusal of sick requests and attachments. Exercise login throttling, concurrent and cold requests, DB quota and readiness. Existing DB-backed identity throttles and a 1 MiB request limit apply. Measure the 20-second upstream deadline against Render/Neon combined cold start. Avoid retrying mutations automatically.
4. Follow the hosted demo provisioning procedure below. Verify tenant isolation, cross-year leave submission, return, resubmission, approval, notifications and audit entries. Send instructor access privately and set an end date.
5. Before updates, take an encrypted PostgreSQL custom-format logical backup and rehearse restore into a separate isolated database with recreated roles and grants. Keep earlier verified builds. Roll back images only when their expected migration head matches. Otherwise preserve current audit evidence and rehearse a coordinated restore or forward repair. Neon short restore history complements independent encrypted backups.
6. On expiry, disable deployment access and invites, revoke accounts, rotate credentials and follow owner-approved audit retention and resource removal. Replacing a synthetic database is a separate operator action.

## Hosted demo provisioning

After separate owner approval, verify the direct endpoint, database, revision `0008`, grants and recovery point. Use a trusted Windows checkout with the backend dependencies and operator-only `keyring`. The tool requires an empty application tenant list. Leave the development seed disabled. The Windows credential named `EnterpriseOS-Neon-Demo` must belong to `enterprise_migrator_limited`.

```powershell
python deploy/demo/provision_hosted.py --host <direct-neon-host> --database <approved-demo-db> --provision-0008
```

Confirm the displayed host/database exactly. Each of the primary `north` and isolated `south` companies gets five active accounts. The login pattern is `<company>.<role>@demo.example` with roles `director`, `hr1`, `hr2`, `manager` and `employee`. These synthetic addresses cannot receive recovery mail. The tool verifies separate local Windows Credential Manager entries under `EnterpriseOS-Neon-Demo/accounts/<host>/<database>/<login>` before committing.

Provisioning refuses existing tenants, users or conflicting credentials. A vault write failure rolls back the database and triggers cleanup of matching entries from that attempt. A process interruption or lost commit response can leave vault entries behind. Keep them until an operator privately verifies the database state and reconciles the entries. Never retry automatically or remove credentials for committed accounts.

## Database grants and recovery

Use the migration launcher only for a fresh application schema. The limited migrator owns the objects it creates. Before running the launcher, verify the Neon project, branch, database and effective privileges, and confirm a recovery point. The operator must separately approve remote execution. On Windows, install the operator-only `keyring` tool through the approved environment. The launcher uses database-only configuration and the dedicated Windows migrator credential. HTTP, CSRF, edge and mail settings are required separately for web startup.

```powershell
python deploy/demo/migrate-neon.py --host <direct-neon-host> --database <approved-demo-db> --apply-0008
```

The launcher requests only the migrator credential from Windows Credential Manager. Use the committed [runtime grants](runtime-grants.sql) as the migration object owner after confirming revision `0008`. Check inherited roles and PUBLIC privileges first. The grant script references application objects explicitly and does not touch `public.playing_with_neon`. Stock Alembic drift checking can report that unrelated table. Compare application metadata separately and preserve the table. Demo request detail still reads document metadata. Medical downloads return 404 after authorization and are audited without opening the content table.

### Verify Neon TLS from the client

The Neon proxy terminates the client TLS connection. PostgreSQL's `pg_stat_ssl` describes the connection seen by PostgreSQL on the other side of the proxy. It can report `ssl = false` and a null TLS version even when the client negotiated TLS. Use the live psycopg connection for the client-side check.

For both the operator and runtime roles require `sslmode=verify-full`, `channel_binding=require`, `gssencmode=disable` and `sslrootcert=certifi.where()`. The demo engine supplies the last two settings. Keep the hostname and certificate chain checks enabled. With an already open SQLAlchemy connection from the validated demo engine, the check used by the operator tools is

```python
if not connection.connection.driver_connection.pgconn.ssl_in_use:
    raise RuntimeError("Client TLS verification failed")
```

This flag confirms active encryption. The connection settings enforce hostname verification, CA trust and channel binding during connection establishment. Stop on any validation failure. Check rejection of mismatched hostnames and untrusted roots in a disposable rehearsal. Record only the outcome. Keep credentials and connection URLs out of arguments, logs and repository files.

Exercise the demo under the runtime role, including leave approval. Use controlled, approved aliases for any mail delivery checks.

Use `pg_dump -Fc --no-owner --no-privileges --exclude-table=public.playing_with_neon` under the isolated maintenance credential. Encrypt the dump on the operator machine with a trusted tool and an operator-held key before transfer, verify the encrypted file's checksum, and keep a second encrypted copy. Restore with `pg_restore --single-transaction --exit-on-error --no-owner --no-privileges` into a separate empty database. Reapply role grants, verify head `0008`, and test login, audit permissions and a leave approval before accepting the restore. Pause the API before replacing a database or switching credentials.

## Capacity and integration checks

- Keep one Render worker. The application admits up to 16 authenticated edge requests, including at most two requests on routes that can run Argon2. Excess requests receive 503 before work starts. The database pool allows two connections with zero overflow, a three-second pool wait and a five-second connection timeout. Argon2 uses 64 MiB per operation with the existing parameters. Measure real process memory and authentication latency, including the parallel workspace queries after sign-in, on the 512 MB instance.
- Warm the service manually via a read-only request shortly before the demo. The Vercel route requests an overall 30-second function limit. The edge returns 504 when its 20-second upstream deadline expires before response headers. A timed-out mutation may still have committed. Check state before resubmitting and reuse the original idempotency key where supported. No automatic mutation retry is configured.
- Check delivery to approved aliases and inspect received messages for link rewriting. Keep tokens in URL fragments, use plain-text delivery and disable link tracking where available. If delivery exposes tokens to an additional tracking service, stop that flow pending owner review. Keep hosted logs free of request bodies, URL fragments, and credential headers.
- To rotate the edge secret, pause access, replace it on Render and Vercel, deploy both verified builds, and test that the retired key is rejected before reopening access. Copy no credentials into screenshots or deployment notes.

## README draft

**Live demo — pending verification.** Educational preview with synthetic data. Instructor access is delivered privately after hosted checks pass. Demo services may sleep between sessions.

## Residual risks

Public network traffic can still consume hosted quotas before the application rejects it. An exposed edge key would allow origin impersonation and requires rotation on both providers. Neon is protected by TLS and credentials and remains publicly reachable. Neither the free service quotas nor email delivery provide an availability guarantee. Hosted acceptance and provider eligibility remain prerequisites.
