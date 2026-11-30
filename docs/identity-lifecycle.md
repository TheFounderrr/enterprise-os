# Identity lifecycle

## Accounts and permissions

An account belongs to one company and its email is globally unique. Revision `0005` gives existing users the `ACTIVE` status and keeps their password hashes, IDs, roles and existing sessions. New employees start as `INVITED` without a usable password. Only `ACTIVE` accounts can log in, recover a password or establish a tenant context. Acceptance moves an invited account to `ACTIVE`. Administrative deactivation moves an invited or active account to `DEACTIVATED` and retains the account and historical records. This phase provides no reactivation endpoint.

Directors and HR use the existing employee-management scope for invitations and deactivation. Directors and self are protected targets. HR cannot manage other HR accounts or assign the HR role. The initial director is issued an invitation through operator provisioning. Employee assignments, reports and historical records retain their existing visibility when an account is deactivated.

A provisioned tenant has an invited director and becomes operational for sign-in when that director accepts the invitation and becomes active. The director's account status supplies this distinction. Employee APIs reject director demotion and deactivation, including concurrent requests.

## Operator provisioning and delivery

Run the command from `backend/` in a restricted operator environment with approved database credentials and SMTP configuration. Restrict shell and database access to authorized operators. The application has no public company-registration route.

```text
python -m app.provision --company "Example Company" --director "Example Director" --email director@example.com
```

Company, director and invitation are written in one transaction. Delivery happens only after commit. An SMTP failure leaves a complete company and invited director, and the command prints delivery status without the token. Use `--resend` with the same company and email to replace the pending invitation. Employee creation and replacement return `invitation_sent` for the same reason. Production requires authenticated SMTP with certificate-verified STARTTLS and a canonical HTTPS `APP_ORIGIN`. Loopback HTTP email links are permitted only with explicit development or test mode. Demo seeding also requires `APP_ENV=development` or `APP_ENV=test` and a separately supplied demo password. See [Phase 5 production security](production-security.md) for the exact configuration.

An invitation lasts 24 hours. The database stores its token hash, target company, user, email and expiration. Only the email recipient gets the opaque token. The browser removes the URL fragment when reading it. Replacement and cancellation invalidate the old token. A changed email or role revokes any pending link, and an invited employee can request a replacement from an authorized operator. API responses and validation errors omit submitted token and password values. SMTP failure logs contain only the exception type.

## Transaction and revocation boundary

Login, password recovery, password reset, invitation acceptance, password change and administrative changes serialize on the target account row. Token lookup may precede the lock to resolve the account, then consumption rechecks token identity, expiry and account state under that lock. PostgreSQL commits state changes and token deletion together. Login verifies the password and issues a session while holding the same lock. If login wins the lock first, a subsequent deactivation or credential update deletes the newly issued session. If revocation wins first, login reads the committed account state before checking credentials. Password changes, password reset, role or email changes and deactivation remove all login and reset sessions and outstanding invitations for the account.

Session and account authorization are read together in one SQL statement. Requests that authenticate after revocation commits are rejected if they use a revoked session. A request that already authenticated may complete with its original authorization, including a response already streaming. Revocation does not cancel in-flight database transactions or downloads. A self-service password change rechecks the session after taking the account lock.

## Migration and verification

Apply Alembic `0005` on PostgreSQL. DDL runs transactionally and uses a five-second lock acquisition timeout. PostgreSQL adds the status column with a constant server default and checks the permitted values. Downgrade is blocked if there are inactive accounts or invitations. Dropping status in that case could lose access restrictions. Validate downgrade on a safe staging snapshot before relying on it. Reserve a maintenance window because writes may wait while the migration modifies the schema.

Run the PostgreSQL job against a disposable PostgreSQL 16 database. The lifecycle suite uses synthetic users and intercepts mail in memory. Test fixtures reject attempts to open an SMTP connection. Repeated delivery after an SMTP failure is explicit. This phase has no background mail queue, multi-company account membership or production identity provider integration.
