import os
from pathlib import Path
import runpy
import subprocess
import sys

import certifi
import pytest
from sqlalchemy import event
from sqlalchemy.engine import URL

from app.database_config import migration_engine
from app.settings import ConfigurationError


BACKEND = Path(__file__).resolve().parents[1]
LAUNCHER = BACKEND.parent / "deploy" / "demo" / "migrate-neon.py"
DEMO_URL = URL.create(
    "postgresql+psycopg", "enterprise_migrator_limited", "test-only-password-0123456789",
    "invalid.example", 5432, "demo", {"sslmode": "verify-full", "channel_binding": "require"},
)


def test_demo_migration_passes_strict_libpq_parameters(monkeypatch):
    monkeypatch.setenv("APP_ENV", "demo")
    monkeypatch.setenv("DATABASE_URL", DEMO_URL.render_as_string(hide_password=False))
    engine = migration_engine()

    class NoConnection(Exception):
        pass

    @event.listens_for(engine, "do_connect")
    def inspect_args(dialect, record, args, params):
        assert {key: params[key] for key in ("sslmode", "channel_binding", "sslrootcert", "gssencmode")} == {
            "sslmode": "verify-full", "channel_binding": "require", "sslrootcert": certifi.where(),
            "gssencmode": "disable",
        }
        raise NoConnection

    with pytest.raises(NoConnection):
        engine.connect()


@pytest.mark.parametrize("query", [
    {"sslmode": "require"}, {"channel_binding": "prefer"}, {"sslrootcert": "override.pem"},
])
def test_demo_migration_rejects_unsafe_database_settings(monkeypatch, query):
    monkeypatch.setenv("APP_ENV", "demo")
    monkeypatch.setenv("DATABASE_URL", DEMO_URL.update_query_dict(query).render_as_string(hide_password=False))
    with pytest.raises(ConfigurationError):
        migration_engine()


@pytest.mark.parametrize("mode", ["demo", "production"])
def test_alembic_works_without_web_configuration(mode):
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "PATH") if key in os.environ}
    env.update(APP_ENV=mode, DATABASE_URL=DEMO_URL.render_as_string(hide_password=False))
    result = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "0001", "--sql"],
                            cwd=BACKEND, env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0
    assert "INSERT INTO alembic_version (version_num) VALUES ('0001')" in result.stdout


def test_launcher_reports_only_stage_for_invalid_database_configuration():
    launcher = runpy.run_path(str(LAUNCHER))
    env = {**os.environ, "APP_ENV": "demo", "DATABASE_URL": "invalid-url-with-sensitive-marker"}
    result = subprocess.run([sys.executable, "-c", launcher["MIGRATION_SCRIPT"]], cwd=BACKEND, env=env,
                            capture_output=True, timeout=30)
    assert launcher["STAGES"][result.returncode] == "database configuration"
    assert result.stdout == result.stderr == b""
