from alembic import context
from sqlalchemy import text

from app.core.config import Settings
from app.db.session import database_engine
from app.models import Base

config = context.config


def migrate(connection):
    if connection.scalar(text("select current_schema()")) != "documind":
        raise RuntimeError("Provision the documind schema first.")
    if not connection.scalar(
        text("select exists(select 1 from pg_extension where extname='vector')")
    ):
        raise RuntimeError("Provision the vector extension first.")
    context.configure(
        connection=connection, target_metadata=Base.metadata, compare_type=True
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    context.configure(
        dialect_name="postgresql", target_metadata=Base.metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()
elif config.attributes.get("connection") is not None:
    migrate(config.attributes["connection"])
else:
    engine = database_engine(Settings(), migration=True)
    try:
        with engine.begin() as conn:
            migrate(conn)
    finally:
        engine.dispose()
