import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from app.core.config import Settings
from app.db.session import database_engine
from tests.cluster import temporary_postgres


@pytest.fixture(scope="session")
def cluster():
    with temporary_postgres() as (port, path):
        settings = Settings(
            _env_file=None,
            extraction_worker=False,
            db_host="127.0.0.1",
            db_name="documind_ai",
            db_user="documind_user",
            db_port=port,
            db_passfile=path,
            db_password=None,
            db_migration_password=None,
        )
        engine = database_engine(settings, migration=True)
        try:
            cfg = Config("alembic.ini")
            with engine.begin() as conn:
                cfg.attributes["connection"] = conn
                command.upgrade(cfg, "head")
            with engine.begin() as conn:
                cfg.attributes["connection"] = conn
                assert len(inspect(conn).get_table_names()) == 16
                command.downgrade(cfg, "base")
                assert inspect(conn).get_table_names() == ["alembic_version"]
            with engine.begin() as conn:
                cfg.attributes["connection"] = conn
                command.upgrade(cfg, "head")
            with engine.begin() as conn:
                cfg.attributes["connection"] = conn
                command.check(cfg)
            yield settings
        finally:
            engine.dispose()


@pytest.fixture
async def workspace(cluster):
    import secrets

    from pydantic import SecretStr

    from app.main import create_app
    from tests.test_documents import client, register

    app = create_app(
        cluster.model_copy(
            update={
                "jwt_secret": SecretStr(secrets.token_urlsafe(48)),
                "storage_dir": cluster.db_passfile.parent / secrets.token_hex(8),
            }
        )
    )
    async with app.router.lifespan_context(app), client(app) as api:
        await register(api)
        yield app, api
