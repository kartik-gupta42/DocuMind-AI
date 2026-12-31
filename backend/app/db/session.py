import os
from collections.abc import Iterator
from pathlib import Path

from fastapi import Request
from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.provision import MIGRATOR


def database_engine(settings: Settings, *, migration: bool = False) -> Engine:
    user = MIGRATOR if migration else settings.db_user
    password = settings.db_migration_password if migration else settings.db_password
    passfile = settings.db_passfile
    if not passfile and os.getenv("LOCALAPPDATA"):
        passfile = Path(os.environ["LOCALAPPDATA"]) / "DocuMind-AI" / "pgpass.conf"
    options = {
        "connect_timeout": 4,
        "application_name": "documind-migrations" if migration else "documind-api",
        "options": "-csearch_path=documind,public -clock_timeout=5000",
    }
    if passfile and not password:
        options["passfile"] = str(passfile)
    url = URL.create(
        "postgresql+psycopg",
        username=user,
        password=password.get_secret_value() if password else None,
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
    )
    return create_engine(
        url,
        connect_args=options,
        hide_parameters=True,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=5,
    )


def sessions(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def get_session(request: Request) -> Iterator[Session]:
    """Use with Depends(get_session, scope="function") to commit before sending."""
    with request.app.state.sessions.begin() as session:
        yield session
