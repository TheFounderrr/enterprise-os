# Security checks in CI

The [CI workflow](../.github/workflows/ci.yml) runs on pushes and ordinary pull requests. Jobs run in parallel on separate hosted runners, and failure stops dependent steps within a job. A newer run cancels superseded runs for the same event and ref. Workflows use repository read permissions, avoid stored checkout credentials, and use no production secrets. GitHub-hosted runs are separate from local verification.

## Required status checks

Use the run from GitHub Actions as the source for the check contexts. The job names are:

| Required check name | What it verifies |
| --- | --- |
| Backend quality and SQLite | Python from `.python-version`, pinned requirements, pip consistency, compilation and the SQLite suite |
| PostgreSQL 16 integration and migrations | Disposable PostgreSQL 16, fresh migration, exact head `0008`, schema drift, historical upgrade tests, tenant boundaries and database grants |
| Frontend, browser and live ClamAV | Node from `.nvmrc`, `npm ci`, lint, production build, TypeScript, and desktop/mobile Playwright with PostgreSQL 16 and a real ClamAV daemon |
| Dependency security audits | Python runtime and test pins, and the npm runtime/development lockfile |
| Static security and workflow validation | Repository Semgrep rules and actionlint |
| Secret detection | Gitleaks Git history and local configuration hygiene |
| Container build, startup and vulnerability scan | Compose syntax, both application images, non-root runtime, migration exit status, readiness, shutdown, fail-closed production startup and Trivy |

In Phase 8, require pull requests on `main`, add all seven required GitHub Actions checks, block force pushes and branch deletion, and require conversation resolution. For a solo maintainer, leave the required approval count at zero until another eligible reviewer is available. Consider requiring the branch to be up to date before merging if concurrent changes become common. Confirm each exact context after the workflow runs. GitHub may display it with the `CI /` prefix. Enable the rules manually using the repository's supported plan. This guide records recommendations and does not represent current remote settings.

## Security policies

- **Dependencies.** `pip check` checks the installation. `pip-audit` blocks any known advisory reported for the pinned Python requirements, including test dependencies. `npm audit --audit-level=high` reports all severities and blocks high and critical findings. The overall audit step also fails on a scanner error. Dependabot groups monthly version updates with one open routine PR per ecosystem, ignores routine major updates, and configures no automatic merge. Dependency Review is optional when GitHub makes it available for the repository's visibility and plan. The mandatory audits work without it.
- **Static analysis.** Semgrep scans application Python and TypeScript against the checked-in rules for dangerous evaluation, shell execution, deserialization, disabled TLS verification, and unsafe HTML. These are targeted rules. Any matching error or scan failure blocks the job. The report shows paths, lines, and rule IDs without code snippets. Review the data flow before classifying a finding. CodeQL and SARIF uploads are optional platform integrations and are not required for these checks.
- **Secrets.** Gitleaks scans the reachable Git history, including the checked-out PR merge commit, with full value redaction. A separate check verifies placeholder assignments in `.env.example`, sensitive ignore rules, and existing tracked files that match ignore rules. The current policy uses the Gitleaks default rules without a repository allowlist. Investigate genuine leaks at their reported location and rotate or revoke the credential through the responsible service. Keep values out of tickets, logs and artifacts.
- **Containers.** Trivy scans dependencies and OS packages in the built backend and frontend images. HIGH and CRITICAL findings block the job, including findings without a fix. The job also fails on scanner errors. Only the runner has the built images.

## Production container maintenance

For v0.5.0-preview.1, Compose builds `enterprise-os-backend:0.5.0-preview.1` and `enterprise-os-frontend:0.5.0-preview.1`. The migration service shares the backend image. Trivy scans these same two tags and fails the job on HIGH or CRITICAL findings or missing reports. Keep both workflow references synchronized with Compose.

Verify the run and both inventories against the exact candidate SHA. The [baseline push run](https://github.com/TheFounderrr/enterprise-os/actions/runs/49148734195) covers `ab5be13`. The release preparation changes require a fresh run. CI uses disposable services. Check the live deployment revisions, edge protection, sessions and tenant boundaries separately using the [demo runbook](../deploy/demo/README.md).

The backend builds a Python 3.12 virtual environment from the pinned binary wheels and copies it into a runtime based on the same digest-pinned official Alpine Python image. Pip is removed from both the copied environment and the runtime base. The build verifies the binary psycopg adapter, native imports and a usable default CA path.

The frontend uses `npm ci` in the digest-pinned Alpine Node builder. The Alpine runtime installs the distribution's Node 24 and CA packages from its signed repository. It receives only standalone output, static assets and public assets from the builder. npm and its package tree stay in the builder. The runtime keeps its Alpine package database for OS inventory, including native libraries.

The Debian Bookworm candidates inherited the original blocking OS findings. Debian Trixie fixes several of those advisories but still lists other findings reported by the gate. Distroless, Ubuntu Chiseled and hardened runtimes were not selected for this candidate. They would need separate verification of Python 3.12 or Node 24, ABI and TLS compatibility, Compose health checks, migrations and scan coverage. No commercial registry is required for the selected design.

For updates, confirm the official manifest digest and signed repository versions for each supported architecture. Review the Python wheel and Next.js musl compatibility, then rebuild and run the hosted startup, migration, browser, and vulnerability gates. Base references and direct Alpine packages are pinned. Transitive Alpine packages resolve from the maintained signed repository, so a later rebuild can pick up newer dependency revisions. Do not treat a tag or a published base scan as evidence for the final image.

The container job logs image IDs and byte sizes and retains a three-day inventory containing only target, ecosystem, advisory, package, installed and fixed versions, severity, and status. The unfiltered scanner exit code still blocks the job.

Handle confirmed findings in a reviewed PR. If a finding needs a temporary exception, document the exact advisory or rule and affected location, owner, justification, compensating controls and expiration. Avoid blanket ignores and remove exceptions once the issue is fixed. This phase introduces no exceptions.

## Migrations, permissions and scanner

The PostgreSQL job requires a connection to a disposable database named `enterprise_test` and errors if its connection setting is absent. Fixtures verify PostgreSQL 16 and isolate migration scenarios in separate schemas. Tests cover legacy attachment preservation and quarantine in `0006`, along with supported upgrades and intentional downgrade restrictions.

The permission test creates temporary migration, application and maintenance roles inside a rolled-back transaction. It checks non-superuser application access, document writes and reads, audit inserts, denial of audit edits and deletion by the application, and scoped retention under the maintenance role. Content reads and medical metadata changes remain restricted to the tested grants. Tenant isolation still depends on the application policy and composite database constraints. Verify the actual production role grants and ownership separately.

Browser CI starts the official ClamAV 1.4 LTS image on loopback. It waits for a daemon response, checks a synthetic clean PDF and the official harmless EICAR detection fixture in memory, and uses the real scanner for the existing Playwright attachment upload. Unit tests independently check unavailable and timed-out scanners. Production medical uploads remain disabled. [ClamAV container documentation](https://docs.clamav.net/manual/Installing/Docker.html) · [EICAR test file](https://www.eicar.org/download-anti-malware-testfile/)

The existing mobile skip remains visible. The skipped test resizes the desktop browser to exercise desktop and narrow widths, while separate mobile projects still run authentication, role dashboards and document flows. CI disables browser traces, screenshots and videos. The three-day failure artifact contains only project name, test source line, status and duration. API logs, browser logs and response bodies stay off the artifact.

## Local verification

Run these commands from the indicated directory with the repository's pinned runtimes.

- **Backend from `backend/`.** Install `requirements-test.txt`, then run `python -m pip check`, `python -m compileall -q app tests`, and `python -m pytest -ra`.
- **PostgreSQL from `backend/`.** Point `DATABASE_URL` at fresh synthetic PostgreSQL 16 data in `enterprise_test`. Run `python -m alembic upgrade head`, `PYTHONPATH=. python ../scripts/ci/check_migrations.py` and `python -m alembic check`. Set `ENTERPRISE_TEST_DATABASE_URL` to the same URL and `ENTERPRISE_REQUIRE_POSTGRES=1`, then run the full suite. Set `PYTHONPATH` using PowerShell environment syntax on Windows.
- **Frontend from `frontend/`.** Run `npm ci`, `npm run lint`, `npm run build`, and `npm run typecheck`. Set `BACKEND_URL` before building when using a nondefault backend port. Run `npm run e2e` against the production Next build with a disposable seeded test database and local ClamAV.
- **Supply chain from the repository root.** Run `python -m pip_audit --no-deps --disable-pip -r backend/requirements-test.txt`, `python scripts/ci/static_analysis.py`, `python scripts/ci/check_secret_policy.py`, `actionlint`, and `gitleaks git --redact=100 --log-opts="--all HEAD" .`. Run `npm audit --audit-level=high` from `frontend/`. The Git history scan does not include unstaged changes. Use a separate redacted directory scan of tracked and nonignored files for local work.
- **Docker from the repository root.** Follow the workflow's Compose steps with a unique project name, generated disposable password, and fresh volume. Scope shutdown and deletion to that disposable project. Run Trivy with the workflow's thresholds.

## Tool pins and reliability

Checkout **v7.0.1**, setup-python **v7.1.0**, setup-node **v7.1.0**, and upload-artifact **v7.0.2** use full upstream commit SHAs in the workflow. Linux actionlint **1.7.12**, Gitleaks **8.30.1**, and Trivy **0.76.2** use upstream release archives verified against committed SHA-256 values. The Python scanner entry versions are pinned and their tool-only transitive dependencies resolve separately from application packages. ClamAV follows the 1.4 LTS patch series so CI can receive scanner updates. PostgreSQL follows the 16 patch series.

Pip and npm cache package downloads using the requirements and lockfile. CI does not cache test databases, credential files, browser captures, or images. Browser CI builds once and reuses the output for tests. Container CI separately builds the actual Dockerfile images for runtime checks. Full-history secret scanning adds checkout time, trading scan speed for historical coverage. Advisory feeds and ClamAV signatures can change with no application change.

Before production rollout, verify the actual HTTPS edge, SMTP, database grants, encryption controls, and scanner configuration with controlled staging data. CI's disposable role tests and local synthetic checks complement those deployment checks.
