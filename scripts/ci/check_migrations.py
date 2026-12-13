"""Require one reviewed migration head and confirm the test database reached it."""

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory

from app.database_config import migration_engine

EXPECTED = "0008"

if __name__ == "__main__":
    heads = ScriptDirectory.from_config(Config("alembic.ini")).get_heads()
    if heads != [EXPECTED]:
        raise SystemExit(f"Expected only migration head {EXPECTED}. Found {heads}.")
    with migration_engine().connect() as connection:
        actual = MigrationContext.configure(connection).get_current_heads()
    if actual != (EXPECTED,):
        raise SystemExit(f"Expected database revision {EXPECTED}. Found {actual}.")
    print(f"Single reviewed migration head {EXPECTED} is applied.")
