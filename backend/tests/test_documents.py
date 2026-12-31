import hashlib
import secrets
from io import BytesIO
from zipfile import ZipFile

import pymupdf
import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from pydantic import SecretStr
from sqlalchemy import select

from app.main import create_app
from app.models import Document
from app.storage.files import stage_delete

pytestmark = [pytest.mark.postgres, pytest.mark.anyio]
BASE = "/api/v1/documents"
HEADERS = {"Origin": "http://127.0.0.1:5173", "X-DocuMind-CSRF": "1"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def settings(cluster):
    storage = cluster.db_passfile.parent / secrets.token_hex(12)
    storage.mkdir()
    return cluster.model_copy(
        update={
            "storage_dir": storage,
            "jwt_secret": SecretStr(secrets.token_urlsafe(48)),
        }
    )


def client(app):
    return AsyncClient(
        transport=ASGITransport(app=app), base_url="http://127.0.0.1", headers=HEADERS
    )


async def register(api):
    password = secrets.token_urlsafe(20)
    r = await api.post(
        "/api/v1/auth/register",
        json={
            "name": "Reader",
            "email": secrets.token_hex(9) + "@example.com",
            "password": password,
            "confirm_password": password,
        },
    )
    assert r.status_code == 201


def sample(ext, color="blue"):
    stream = BytesIO()
    if ext == "pdf":
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((60, 80), "DocuMind test")
            return pdf.tobytes()
    if ext == "docx":
        with ZipFile(stream, "w") as z:
            z.writestr(
                "[Content_Types].xml",
                '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
            )
            z.writestr(
                "_rels/.rels",
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="word/document.xml" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"/></Relationships>',
            )
            z.writestr(
                "word/document.xml",
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Hello</w:t></w:r></w:p></w:body></w:document>',
            )
    else:
        Image.new("RGB", (24, 24), color).save(
            stream, format="PNG" if ext == "png" else "JPEG"
        )
    return stream.getvalue()


def send(api, name, body, **kwargs):
    return api.post(BASE + "/upload", files={"file": (name, body)}, **kwargs)


@pytest.fixture
async def api(settings):
    app = create_app(settings)
    async with app.router.lifespan_context(app), client(app) as browser:
        await register(browser)
        yield browser, app


@pytest.mark.parametrize("ext", ["pdf", "docx", "png", "jpg", "jpeg"])
async def test_store_and_remove(api, settings, ext):
    browser, _app = api
    content = sample(ext)
    name = "Résumé दस्तावेज." + ext
    uploaded = await send(browser, name, content)
    assert uploaded.status_code == 201, uploaded.text
    info = uploaded.json()
    assert info["filename"] == name and info["status"] == "pending"
    assert (
        info["size_bytes"] == len(content)
        and info["sha256"] == hashlib.sha256(content).hexdigest()
    )
    assert "storage_key" not in info and str(settings.storage_dir) not in uploaded.text
    path = BASE + "/" + info["id"]
    files = list(settings.storage_dir.iterdir())
    assert len(files) == 1 and files[0].name != name
    assert (await browser.get(path)).json() == info
    result = await browser.get(path + "/download")
    assert (
        result.content == content
        and "attachment" in result.headers["content-disposition"]
    )
    assert result.headers["content-type"] == info["media_type"]
    assert (await browser.delete(path)).status_code == 204
    assert (await browser.get(path)).status_code == 404
    assert not list(settings.storage_dir.iterdir())


async def test_private_and_duplicate(api, settings):
    browser, app = api
    body = sample("png")
    info = (await send(browser, "x.png", body)).json()
    path = BASE + "/" + info["id"]
    duplicate = await send(browser, "renamed.png", body)
    assert (
        duplicate.status_code == 409
        and duplicate.json()["code"] == "duplicate_document"
    )
    assert len(list(settings.storage_dir.iterdir())) == 1
    async with client(app) as other:
        for route in [BASE, path, path + "/download"]:
            assert (await other.get(route)).status_code == 401
        assert (await other.delete(path)).status_code == 401
        assert (await send(other, "x.png", body)).status_code == 401
        await register(other)
        assert (await other.get(BASE)).json()["total"] == 0
        assert (await other.get(path)).status_code == 404
        assert (await other.get(path + "/download")).status_code == 404
        assert (await other.delete(path)).status_code == 404
        assert (await send(other, "x.png", body)).status_code == 201
    browser.headers.pop("x-documind-csrf")
    assert (await browser.delete(path)).status_code == 403
    assert (await send(browser, "x.png", body)).status_code == 403
    assert (await browser.get(path + "/download")).content == body


async def test_filters(api):
    browser, _ = api
    for name, ext in [
        ("Zeta.pdf", "pdf"),
        ("Alpha.png", "png"),
        ("Budget%.jpeg", "jpeg"),
    ]:
        assert (await send(browser, name, sample(ext))).status_code == 201
    res = (
        await browser.get(
            BASE, params={"page_size": 1, "page": 2, "sort": "filename", "order": "asc"}
        )
    ).json()
    assert res["total"] == 3 and res["items"][0]["filename"] == "Budget%.jpeg"
    for params in (
        {"search": "ALPHA"},
        {"search": "%"},
        {"file_type": "jpg", "status": "pending"},
    ):
        assert (await browser.get(BASE, params=params)).json()["total"] == 1
    for params in (
        {"page": 0},
        {"page_size": 101},
        {"sort": "bad"},
        {"owner_id": "other"},
    ):
        assert (await browser.get(BASE, params=params)).status_code == 422


async def test_invalid_files(api, settings):
    browser, _ = api
    spoof = await browser.post(
        BASE + "/upload", files={"file": ("ok.png", sample("png"), "application/pdf")}
    )
    assert spoof.status_code in (415, 422)
    for name, data in [
        ("file.txt", b"text"),
        ("empty.pdf", b""),
        ("../bad.png", sample("png")),
        ("bad.pdf", b"%PDF-1.7 corrupt"),
        ("bad.jpg", sample("png")),
        ("fake.docx", b"PK\x03\x04bad"),
        ("COM1.png", sample("png")),
    ]:
        assert (await send(browser, name, data)).status_code in (415, 422)
    assert (await browser.get(BASE)).json()["total"] == 0
    assert not list(settings.storage_dir.iterdir())


async def test_limits(settings):
    app = create_app(settings.model_copy(update={"max_upload_bytes": 64}))
    async with app.router.lifespan_context(app), client(app) as browser:
        await register(browser)
        assert (await send(browser, "a.png", sample("png"))).status_code == 413
        assert (await send(browser, "large.pdf", b"a" * 70000)).status_code == 413

        async def chunks():
            for _ in range(7):
                yield b"a" * 10000

        response = await browser.post(
            BASE + "/upload",
            headers={"content-type": "multipart/form-data; boundary=abc"},
            content=chunks(),
        )
        assert response.status_code == 413
        assert not list(settings.storage_dir.iterdir())


async def test_persistence_and_delete_rollback(settings):
    app = create_app(settings)
    body = sample("pdf")
    async with app.router.lifespan_context(app), client(app) as first:
        await register(first)
        res = await send(first, "keep.pdf", body)
        path = BASE + "/" + res.json()["id"]
        cookies = first.cookies
    restarted = create_app(settings)
    async with (
        restarted.router.lifespan_context(restarted),
        client(restarted) as second,
    ):
        second.cookies.update(cookies)
        assert (await second.get(path)).json() == res.json()
        with restarted.state.sessions() as db:
            doc = db.scalar(select(Document).where(Document.filename == "keep.pdf"))
            stored = settings.storage_dir / doc.storage_key
            stage_delete(db, stored)
            db.delete(doc)
            db.flush()
            db.rollback()
        assert (await second.get(path + "/download")).content == body
        assert (await second.delete(path)).status_code == 204
