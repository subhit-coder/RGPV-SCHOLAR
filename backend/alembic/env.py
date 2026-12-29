"""Offline SQL needs no credentials. Online changes use the caller's transaction."""

from alembic import context

from app.db.base import SCHEMA
from app.models import Base


def include_name(name, type_, parent_names):
    if type_ == "schema":
        return name == SCHEMA
    return True


options = {
    "target_metadata": Base.metadata,
    "include_schemas": True,
    "include_name": include_name,
    "version_table_schema": SCHEMA,
    "transactional_ddl": True,
}

if context.is_offline_mode():
    context.configure(dialect_name="postgresql", literal_binds=True, **options)
    with context.begin_transaction():
        context.execute("CREATE SCHEMA IF NOT EXISTS scholar")
        context.run_migrations()
else:
    connection = context.config.attributes.get("connection")
    if connection is None or not connection.in_transaction():
        raise RuntimeError("Online migrations require the transaction in python -m app.db.migrate")
    context.configure(connection=connection, **options)
    with context.begin_transaction():
        context.run_migrations()
