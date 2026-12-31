"""Run the built React app against a real temporary PostgreSQL-backed API."""

import os
import secrets
import socket
import subprocess
import threading
import time
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config
from starlette.responses import FileResponse
from starlette.staticfiles import StaticFiles

from app.core.config import Settings
from app.db.session import database_engine
from app.main import create_app
from tests.cluster import temporary_postgres


def run():
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    dist = frontend / "dist"
    if not (dist / "index.html").exists():
        raise RuntimeError("Build the frontend first.")
    files = StaticFiles(directory=dist)
    with temporary_postgres() as (pgport, passfile), socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        settings = Settings(
            _env_file=None,
            environment="test",
            log_level="ERROR",
            db_host="127.0.0.1",
            db_port=pgport,
            db_name="documind_ai",
            db_user="documind_user",
            db_passfile=passfile,
            storage_dir=passfile.parent / "uploads",
            requests_per_minute=600,
            db_password=None,
            db_migration_password=None,
            jwt_secret=secrets.token_urlsafe(48),
            allowed_origins=(origin,),
            health_per_minute=500,
            auth_per_minute=60,
        )
        engine = database_engine(settings, migration=True)
        with engine.begin() as conn:
            cfg = Config("alembic.ini")
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "head")
        engine.dispose()
        from uuid import uuid4

        from app.models import User
        from app.services.auth import hash_password

        admin_id = uuid4()
        test_pass = secrets.token_urlsafe(25)
        api = create_app(settings.model_copy(update={"admin_id": admin_id}))
        with api.state.sessions.begin() as db:
            hashed = hash_password(test_pass)
            db.add(
                User(
                    id=admin_id,
                    email="operator@example.org",
                    display_name="Operator",
                    password_hash=hashed,
                )
            )
            for label in ["desktop", "tablet", "mobile"]:
                db.add(
                    User(
                        email=label + "@example.org",
                        display_name=label,
                        password_hash=hashed,
                    )
                )

        async def application(scope, receive, send):
            if scope["type"] != "http" or scope["path"].startswith("/api/"):
                return await api(scope, receive, send)
            if scope["path"].startswith("/assets/") or scope["path"] in (
                "/library.svg",
                "/stack.svg",
                "/mark.svg",
            ):
                return await files(scope, receive, send)
            return await FileResponse(dist / "index.html")(scope, receive, send)

        server = uvicorn.Server(
            uvicorn.Config(
                application,
                access_log=False,
                proxy_headers=False,
                log_level="error",
                timeout_graceful_shutdown=10,
            )
        )
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.1)
            if not server.started:
                raise RuntimeError("Browser test server did not start.")
            subprocess.run(
                [
                    "node",
                    "node_modules/@playwright/test/cli.js",
                    "test",
                    "--workers=3",
                    *(
                        ["--grep", os.environ["DOCUMIND_BROWSER_FILTER"]]
                        if os.getenv("DOCUMIND_BROWSER_FILTER")
                        else []
                    ),
                    "--reporter=list",
                ],
                cwd=frontend,
                env={
                    **{
                        k: v
                        for k, v in os.environ.items()
                        if k.upper() != "DOCUMIND_LLM_API_KEY"
                    },
                    "DOCUMIND_BROWSER_URL": origin,
                    "DOCUMIND_TEMP_OPERATOR": test_pass,
                },
                check=True,
            )
        finally:
            server.should_exit = True
            # Allow active connections and each of the three worker joins to
            # finish before the temporary PostgreSQL cluster is removed.
            thread.join(timeout=50)
            if thread.is_alive():
                raise RuntimeError("Browser API did not shut down in time.")


if __name__ == "__main__":
    run()
