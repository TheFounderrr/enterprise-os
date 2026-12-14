"""Database settings shared by the web app and migration entry points."""

import os

import certifi
from dotenv import dotenv_values
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from .settings import ROOT, ConfigurationError, database_url


def validate_database_url(url, mode):
    if mode in ("production", "demo"):
        password = url.password or ""
        if (url.drivername != "postgresql+psycopg" or not all((url.host, url.database, url.username))
                or url.username.lower() == "postgres" or len(password) < 24 or len(set(password)) < 8
                or url.query.get("sslmode") != "verify-full"
                or {"host", "hostaddr", "user", "password", "dbname", "service", "options"} & url.query.keys()):
            raise ConfigurationError("Production requires a dedicated PostgreSQL account and verify-full TLS.")
    if mode == "demo" and (url.query.get("channel_binding") != "require"
                           or url.query.keys() - {"sslmode", "channel_binding"}):
        raise ConfigurationError("Demo requires channel_binding=require and uses the bundled CA roots.")


def demo_connect_args():
    return {"connect_timeout": 5, "gssencmode": "disable", "sslrootcert": certifi.where()}


def operator_engine(url, mode):
    if mode not in ("development", "test", "production", "demo"):
        raise ConfigurationError("Invalid APP_ENV.")
    validate_database_url(url, mode)
    connect_args = demo_connect_args() if mode == "demo" else {}
    return create_engine(url, poolclass=NullPool, hide_parameters=True, connect_args=connect_args)


def migration_engine():
    mode = os.environ.get("APP_ENV")
    if mode is None:
        mode = dotenv_values(ROOT / ".env").get("APP_ENV")
    return operator_engine(database_url(), mode or "development")
