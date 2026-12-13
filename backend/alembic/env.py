from alembic import context

from app.database_config import migration_engine
from app.models import Base


def run_online(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    context.configure(url=migration_engine().url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    connection = context.config.attributes.get("connection")
    if connection is None:
        with migration_engine().connect() as connection:
            run_online(connection)
    else:
        run_online(connection)

