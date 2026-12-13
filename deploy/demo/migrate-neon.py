"""Operator-only migration of a fresh educational Neon database."""

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

from sqlalchemy.engine import URL


ROLE = "enterprise_migrator_limited"
SERVICE = "EnterpriseOS-Neon-Demo"
BACKEND = Path(__file__).resolve().parents[2] / "backend"

STAGES = {
    10: "dependency imports",
    11: "database configuration",
    12: "verified PostgreSQL connection",
    13: "target, role and client TLS verification",
    14: "advisory lock acquisition",
    15: "fresh-target verification",
    16: "Alembic upgrade",
    17: "revision verification",
}

MIGRATION_SCRIPT = """
import sys

stage = 10
try:
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text
    from app.database_config import migration_engine
    from app.models import Base

    stage = 11
    engine = migration_engine()
    stage = 12
    with engine.connect() as connection:
        stage = 13
        connection.execute(text('SET TRANSACTION READ ONLY'))
        expected = ('enterprise_migrator_limited', engine.url.database, 'public', True, True)
        actual = connection.execute(text('''SELECT current_user, current_database(), current_schema()::text,
            current_setting('server_version_num')::int BETWEEN 160000 AND 169999,
            has_schema_privilege(current_user, 'public', 'USAGE') AND
            has_schema_privilege(current_user, 'public', 'CREATE')''')).one()
        if actual != expected or not connection.connection.driver_connection.pgconn.ssl_in_use:
            raise RuntimeError('Target or role verification failed')
        stage = 14
        # Session lock survives the read-only transaction and protects cooperating launchers.
        if not connection.scalar(text('SELECT pg_try_advisory_lock(861629008)')):
            raise RuntimeError('Another migration launcher holds the lock')
        stage = 15
        relations = set(connection.scalars(text('''SELECT relname FROM pg_class
            JOIN pg_namespace ON pg_namespace.oid = relnamespace WHERE nspname = 'public' ''')))
        if (set(Base.metadata.tables) | {'alembic_version'}) & relations:
            raise RuntimeError('Target contains existing application objects')
        stage = 16
        connection.rollback()
        config = Config('alembic.ini')
        config.attributes['connection'] = connection
        command.upgrade(config, '0008')
        stage = 17
        if connection.scalar(text('SELECT version_num FROM public.alembic_version')) != '0008':
            raise RuntimeError('Unexpected migration revision')
except Exception:
    sys.exit(stage)
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--database", required=True)
    parser.add_argument("--apply-0008", action="store_true", required=True)
    args = parser.parse_args()
    if (sys.platform != "win32" or not re.fullmatch(r"ep-(?![a-z0-9-]*-pooler\.)[a-z0-9-]+\.[a-z0-9.-]+\.neon\.tech", args.host)
            or not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", args.database)):
        parser.error("Use Windows and the approved direct Neon hostname and database name.")
    if input(f"Type {args.host}/{args.database} to confirm the approved fresh demo target: ") != f"{args.host}/{args.database}":
        parser.exit(1, "Target confirmation failed.\n")

    try:
        from keyring.backends.Windows import WinVaultKeyring

        password = WinVaultKeyring().get_password(SERVICE, ROLE)
    except Exception:
        parser.exit(1, "Migration failed during migrator credential retrieval.\n")
    if not password:
        parser.exit(1, "Migrator credential unavailable.\n")

    try:
        url = URL.create("postgresql+psycopg", ROLE, password, args.host, 5432, args.database,
                         {"sslmode": "verify-full", "channel_binding": "require"})
        env = {key: value for key, value in os.environ.items() if not key.upper().startswith("PG")}
        env.update(APP_ENV="demo", DATABASE_URL=url.render_as_string(hide_password=False))
        result = subprocess.run([sys.executable, "-c", MIGRATION_SCRIPT], cwd=BACKEND, env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    except Exception:
        parser.exit(1, "Migration launcher failed during child process startup.\n")
    if result.returncode:
        stage = STAGES.get(result.returncode, "child process execution")
        parser.exit(1, f"Migration failed during {stage}. Verify target state privately.\n")
    print("Migration verified at revision 0008.")


if __name__ == "__main__":
    main()
