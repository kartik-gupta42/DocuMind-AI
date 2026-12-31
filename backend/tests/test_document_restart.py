"""Verify stored bytes and cookie access across a real server restart."""

import multiprocessing
import secrets
import socket
import time
from contextlib import contextmanager
from io import BytesIO

import httpx
import pytest
import uvicorn
from PIL import Image
from pydantic import SecretStr

from app.main import create_app
from tests.test_documents import BASE, HEADERS


def serve(settings, sock):
    server = uvicorn.Server(
        uvicorn.Config(create_app(settings), log_level="error", proxy_headers=False)
    )
    server.run(sockets=[sock])


@contextmanager
def running(settings):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        process = multiprocessing.get_context("spawn").Process(
            target=serve, args=(settings, sock)
        )
        process.start()
        try:
            with httpx.Client(
                base_url=origin, headers=HEADERS, trust_env=False, timeout=15
            ) as api:
                for _ in range(150):
                    assert process.is_alive()
                    try:
                        if api.get(BASE).status_code == 401:
                            break
                    except httpx.ConnectError:
                        pass
                    time.sleep(0.1)
                else:
                    pytest.fail("Server did not become ready")
                yield api
        finally:
            process.terminate()
            process.join(10)
            assert not process.is_alive()


@pytest.mark.postgres
def test_server_restart(cluster):
    storage = cluster.db_passfile.parent / "restart"
    settings = cluster.model_copy(
        update={
            "storage_dir": storage,
            "jwt_secret": SecretStr(secrets.token_urlsafe(48)),
        }
    )
    stream = BytesIO()
    Image.frombytes("RGB", (700, 700), secrets.token_bytes(700 * 700 * 3)).save(
        stream, "PNG"
    )
    original = stream.getvalue()
    with running(settings) as api:
        password = secrets.token_urlsafe(24)
        assert (
            api.post(
                "/api/v1/auth/register",
                json={
                    "name": "Restart test",
                    "email": secrets.token_hex(12) + "@example.com",
                    "password": password,
                    "confirm_password": password,
                },
            ).status_code
            == 201
        )
        result = api.post(
            BASE + "/upload", files={"file": ("large.png", original, "image/png")}
        )
        assert result.status_code == 201
        path = BASE + "/" + result.json()["id"]
        cookies = api.cookies
    with running(settings) as api:
        api.cookies.update(cookies)
        assert api.get(BASE).json()["total"] == 1
        assert api.get(path).json() == result.json()
        assert api.get(path + "/download").content == original
        assert api.delete(path).status_code == 204
        assert not list(storage.iterdir())


@pytest.mark.postgres
def test_page_restart(cluster):
    from tests.test_documents import sample

    settings = cluster.model_copy(
        update={
            "storage_dir": cluster.db_passfile.parent / "restart-pages",
            "jwt_secret": SecretStr(secrets.token_urlsafe(48)),
            "extraction_worker": True,
        }
    )
    with running(settings) as api:
        password = secrets.token_urlsafe(24)
        assert (
            api.post(
                "/api/v1/auth/register",
                json={
                    "name": "Page Reader",
                    "email": secrets.token_hex(10) + "@example.com",
                    "password": password,
                    "confirm_password": password,
                },
            ).status_code
            == 201
        )
        result = api.post(
            BASE + "/upload",
            files={"file": ("original.pdf", sample("pdf"), "application/pdf")},
        )
        path = BASE + "/" + result.json()["id"]
        cookies = api.cookies
        for _ in range(120):
            state = api.get(path + "/extraction").json()
            if state["status"] in ("ready", "failed"):
                break
            time.sleep(0.3)
        assert state["status"] == "ready"
        assert state["pages"][0]["content"] == "DocuMind test"
        for _ in range(60):
            index = api.get(path + "/embeddings").json()
            if index["status"] in ("completed", "failed"):
                break
            time.sleep(1.5)
        assert index["status"] == "completed", index
        assert index["vector_count"] == 1 and index["dimensions"] == 384
    with running(settings) as api:
        api.cookies.update(cookies)
        assert api.get(path + "/extraction").json() == state
        assert api.get(path + "/embeddings").json() == index
        found = api.post(
            "/api/v1/search", json={"query": "DocuMind", "mode": "keyword"}
        )
        assert found.status_code == 200
        assert found.json()["results"][0]["document_id"] == result.json()["id"]
        assert api.post(path + "/embeddings/reprocess", json={}).json() == index
        assert api.delete(path).status_code == 204
