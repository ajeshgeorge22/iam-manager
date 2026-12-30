from alembic import context
from sqlalchemy import create_engine, text

from iam_architect.core.config import settings
from iam_architect.db.models import Base

SCHEMAS = {"app", "audit", "knowledge"}


def include(obj, name, kind, reflected, compare_to):  # type: ignore[no-untyped-def]
    return kind != "table" or obj.schema in SCHEMAS


with create_engine(settings().database_url.get_secret_value()).connect() as connection:
    for schema in sorted(SCHEMAS | {"graph"}):
        connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema}"))
    connection.commit()
    context.configure(connection=connection, target_metadata=Base.metadata, include_schemas=True, include_object=include, version_table_schema="app")
    with context.begin_transaction():
        context.run_migrations()
