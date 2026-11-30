# Phase 5 production security

Use `APP_ENV=production` explicitly on every API process and operator command. The bundled Compose stack is for local development. It supplies an internal database URL and local HTTP health probes. Deploy the existing frontend and backend images behind a managed HTTPS edge with a PostgreSQL service and SMTP relay.

| Variable | Production value |
| --- | --- |
| `APP_ORIGIN` | Canonical public HTTPS origin used in invitation and recovery links. Include a nondefault port when applicable. |
| `ALLOWED_ORIGINS` | Comma-separated exact HTTPS origins including `APP_ORIGIN`. Keep the frontend and API on one origin. |
| `TRUSTED_HOSTS` | Comma-separated exact allowed DNS hostnames including the public hostname. Omit ports and wildcards. |
| `TRUSTED_PROXIES` | Actual immediate private proxy IP addresses or narrowly scoped CIDRs. |
| `CSRF_SECRET` | Shared across API workers and replicas. Generate 32 random bytes with `secrets.token_hex(32)` and store the hex string in the deployment secret store. Rotating it invalidates outstanding CSRF tokens. |
| `DATABASE_URL` | `postgresql+psycopg` URL for a dedicated account with a generated password of at least 24 characters and `sslmode=verify-full`. Mount the database CA and set `sslrootcert` when necessary. Restrict database privileges separately. |
| `COOKIE_SECURE` | `true`. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_SENDER`, `SMTP_USERNAME`, `SMTP_PASSWORD` | Authenticated SMTP submission with certificate-verified STARTTLS. The default port is 587. |
| `APP_DEBUG`, `DEMO_SEED` | `false`. Production also disables OpenAPI and interactive API docs. |

## HTTPS edge

- Terminate public TLS at the edge. Redirect public HTTP there and restrict both upstreams to the private deployment network. Route `/api/` directly to FastAPI and other paths to a production Next.js build. The Next.js API rewrite supports local development.
- Forward the validated public `Host`. Strip client-supplied forwarding headers. Replace `X-Forwarded-Proto` with the actual edge protocol and `X-Enterprise-Client-IP` with the edge-verified client address for login and recovery throttling. The API uses forwarding metadata only from its configured immediate peers. Keep Uvicorn's `--no-proxy-headers --no-access-log` flags.
- Route readiness and liveness probes via the trusted edge over HTTPS. Verify transport rejection, exact host matching, per-client throttling and an unauthenticated API health response before rollout.
- Apply HSTS on HTTPS frontend responses at the edge. Preserve the backend's HSTS on API responses. Preserve application CSP and cache headers, including on API errors and attachments. Do not add a second CSP header or cache workspace HTML, API responses, or any response setting a cookie. Hashed Next.js static assets can be cached.
- Limit production API bodies to 1 MiB, including multipart leave forms. This keeps supported forms within the limit and avoids temporary files in the parser for rejected attachments. Local development and testing allow 11 MiB for multipart requests to cover the existing 10 MiB attachment limit plus form overhead. The backend checks bytes and framing before parsing. Set matching edge limits, connection limits and read timeouts. Production rejects sick-leave submissions and attachments on the request create and resubmit routes. See the [document and audit guide](document-security.md) for the controls that must be verified before enabling uploads.

## Browser security

The API client requests a non-cacheable token from `GET /api/auth/csrf` with `X-CSRF-Bootstrap: 1` before any mutation. The API signs a random nonce and ten-minute expiry with HMAC-SHA-256. The signature binds to the current session cookie or, before login, an eight-hour HttpOnly anonymous browser cookie. The browser sends the token in `X-CSRF-Token` and keeps it in memory for the pending request. The middleware checks the exact `Origin` or falls back to the origin parsed from `Referer` when the browser supplies no Origin. It verifies the signature and expiry before dispatching state-changing requests, including login, logout, recovery, password changes, invitation acceptance, and multipart submissions. HTTP reads do not mutate business state. The existing document GET still records its server-side download audit event.

The production authentication cookie is `__Host-enterprise_session` with `Secure`, `HttpOnly`, `SameSite=Lax`, `Path=/`, no Domain and an eight-hour age. The backend also enforces stored expiration and revocation. Login rotates the session and invalidates a token issued against an earlier cookie. A stale tab may need to retry a request manually after a concurrent session change. The client never automatically replays mutations. Production rollout requires users with old cookie names to sign in again. Local development retains the unprefixed cookie and `/api` scope, with Secure controlled by `COOKIE_SECURE`.

Credentialed CORS is limited to configured origins, browser methods, and the three request headers used by the client. The supported deployment keeps credentials same-origin. If separately approved same-site origins are needed, verify cookie behavior and preflights in the target browsers. Cross-site cookie authentication is outside this policy.

Next.js renders workspace pages dynamically to attach a new script nonce on each document. The production build has no inline script exception. Inline style attributes support progress indicators and charts. Only Next.js development mode permits script evaluation for tooling. API responses use an inert CSP. The development Swagger and ReDoc pages have a separate policy that allows their CDN assets and inline bootstrap. Pages and API responses restrict framing, sniffing, referrers and access to camera, microphone and geolocation. Invitation and reset URLs carry credentials in the fragment, and the frontend removes the fragment after reading it.

## Logging and verification

API validation errors give field locations and static error messages. Application errors return generic responses and log a fixed message without exception text. Keep database statement logging, request dumps, SMTP debug logging and any browser analytics that capture URL fragments disabled. Configure proxy and monitoring logs to omit cookies, authorization headers, CSRF headers, query strings, and request and response bodies. Mail infrastructure itself has access to delivered invitation and reset links.

Run the backend suite from `backend` with `python -m pytest -q`. To run the full integration suite, use a disposable PostgreSQL database named `enterprise_test`, migrate it to head, run `python -m alembic check`, and set `ENTERPRISE_TEST_DATABASE_URL`. Tests intercept SMTP. From `frontend`, run `npm run lint`, `npm run build`, `npm run typecheck`, and `npm run e2e` against a fresh test-only demo instance. Audit dependencies with `npm audit` and `python -m pip_audit -r backend/requirements.txt`. Validate local Compose with `docker compose config --quiet`.

Before rollout, repeat these checks with PostgreSQL 16 and a staging HTTPS edge. Confirm browser hydration and navigation under CSP, cookie lifecycle, health checks, sanitized edge logs, private upstreams, database certificate validation and authenticated SMTP with a controlled test mailbox. Account changes revoke subsequent requests; requests authorized before revocation can finish. Director protections apply through the application API and operator provisioning flow. Database operators must preserve those invariants when managing data directly.
