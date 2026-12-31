import secrets

import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import func, select

from app.core.config import Settings
from app.db.archive import archive
from app.db.session import database_engine
from app.main import create_app
from app.models import AuthSession
from tests.cluster import temporary_postgres
from tests.test_documents import client, sample, send


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.postgres
async def test_recovery(tmp_path):
    # Use two fresh clusters so that other tests cannot contribute documents.
    folder = tmp_path / "snapshot"
    password = secrets.token_urlsafe(24)
    account = {"email": "restore@example.org", "password": password}
    for restore in (False, True):
        controls = {}
        with temporary_postgres(controls=controls) as (port, passfile):
            settings = Settings(
                _env_file=None,
                db_host="127.0.0.1",
                db_port=port,
                db_passfile=passfile,
                db_name="documind_ai",
                db_user="documind_user",
                db_password=None,
                db_migration_password=None,
                storage_dir=passfile.parent / "files",
                jwt_secret=SecretStr(secrets.token_urlsafe(48)),
                extraction_worker=False,
            )
            engine = database_engine(settings, migration=True)
            with engine.begin() as conn:
                cfg = Config("alembic.ini")
                cfg.attributes["connection"] = conn
                command.upgrade(cfg, "head")
            engine.dispose()
            app = create_app(settings)
            async with app.router.lifespan_context(app), client(app) as api:
                if not restore:
                    res = await api.post(
                        "/api/v1/auth/register",
                        json={
                            **account,
                            "name": "Reader",
                            "confirm_password": password,
                        },
                    )
                    assert res.status_code == 201
                    content = sample("pdf")
                    uid = (await send(api, "saved.pdf", content)).json()["id"]
                    # Keep the same pool and session cookie through a real outage.
                    health = "/api/v1/health/database"
                    assert (await api.get(health)).status_code == 200
                    controls["stop"]()
                    try:
                        unavailable = await api.get(health)
                        assert unavailable.status_code == 503
                        assert "documind_user" not in unavailable.text
                        assert (await api.get("/api/v1/health")).status_code == 200
                    finally:
                        controls["start"]()
                    assert (await api.get(health)).status_code == 200
                    download = await api.get(f"/api/v1/documents/{uid}/download")
                    assert download.status_code == 200 and download.content == content
                    assert archive(settings, folder) == 1
                else:
                    assert archive(settings, folder, True) == 1
                    with app.state.sessions() as db:
                        assert (
                            db.scalar(select(func.count()).select_from(AuthSession))
                            == 0
                        )
                    assert (
                        await api.post("/api/v1/auth/login", json=account)
                    ).status_code == 200
                    assert (
                        await api.get("/api/v1/documents/" + uid + "/download")
                    ).content == content
                    with pytest.raises(ValueError, match="empty database"):
                        archive(settings, folder, True)
