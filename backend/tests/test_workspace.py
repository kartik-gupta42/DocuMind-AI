import asyncio
import secrets
from threading import Event
from uuid import UUID

import pymupdf
import pytest

from app.core.recover import reset
from app.extraction.pdf import read_pdf
from app.schemas.auth import NewPassword
from app.workers.extraction import process_next
from tests.test_documents import client, register, sample, send
from tests.test_embeddings import process
from tests.test_reports import pages


@pytest.fixture
def anyio_backend():
    return "asyncio"


def test_table(tmp_path):
    path = tmp_path / "grid.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        for y in [10, 50, 90]:
            page.draw_line((10, y), (210, y))
        for x in [10, 110, 210]:
            page.draw_line((x, 10), (x, 90))
        for i, s in enumerate(["Code", "Count", "Alpha", "721"]):
            page.insert_text((20 + 100 * (i % 2), 30 + 40 * (i // 2)), s)
        doc.save(path)
    metadata, _ = read_pdf(path, None)
    assert metadata["tables"][0]["rows"][1] == ["Alpha", "721"]


@pytest.mark.postgres
@pytest.mark.anyio
async def test_workspace(workspace):
    app, api = workspace
    root = "/api/v1/"
    stats = root + "analytics"
    admin = root + "admin/users"
    me = (await api.get(root + "auth/me")).json()
    assert (await api.get(admin)).status_code == 403
    app.state.settings = app.state.settings.model_copy(
        update={"admin_id": UUID(me["id"])}
    )
    uid, path = await process(
        app,
        api,
        "one.pdf",
        pages(["Contact alan@example.org or 9876543210. Email alan@example.org."]),
    )
    findings = (await api.get(path + "/information")).json()
    assert findings["language"] == "en" and findings["findings"][0]["counts"]
    redacted = (await api.get(path + "/export")).text
    assert (
        "alan" not in redacted
        and "9876543210" not in redacted
        and "[REDACTED]" in redacted
    )
    assert "alan@example.org" in (await api.get(path + "/export?redact=false")).text
    url = root + "documents/upload?version_of=" + str(uid)

    async def revision(browser):
        return await browser.post(
            url, files={"file": ("two.pdf", pages(["Updated document content."]))}
        )

    r = await revision(api)
    assert r.status_code == 201
    later = r.json()["id"]
    assert process_next(app, Event(), UUID(later))
    assert len((await api.get(path + "/versions")).json()) == 2
    assert (
        await api.post(
            root + "search", json={"query": "private term", "mode": "keyword"}
        )
    ).status_code == 200
    record = (await api.get(stats)).json()
    assert record["usage"]["Search"] == 1 and record["statuses"] == {"ready": 2}
    assert sum(record["categories"].values()) == 2 and record["storage"] > 0
    assert any(
        x["stage"] == "extract" and x["count"] == 2 and x["seconds"] is not None
        for x in record["jobs"]
    )
    assert "private term" not in str(record)
    results = await asyncio.gather(*(api.get(stats) for _ in range(12)))
    assert all(
        r.status_code == 200 and r.json()["storage"] == record["storage"]
        for r in results
    )
    async with client(app) as other:
        await register(other)
        assert (await other.get(stats)).json()["usage"] == {}
        for suffix in ["/export", "/information", "/versions"]:
            assert (await other.get(path + suffix)).status_code == 404
        assert (await revision(other)).status_code == 404
        target = (await other.get(root + "auth/me")).json()
        assert (await other.get(admin)).status_code == 403
        assert (await api.get(admin)).status_code == 200
        assert (
            await api.patch(admin + "/" + target["id"], json={"active": False})
        ).status_code == 200
        assert (await other.get(stats)).status_code == 401
        assert (
            await api.patch(admin + "/" + target["id"], json={"active": True})
        ).status_code == 200
    app.state.settings = app.state.settings.model_copy(
        update={"storage_quota_bytes": 1}
    )
    assert (await send(api, "small.jpg", sample("jpg"))).status_code == 413
    secret = secrets.token_urlsafe(24)
    with app.state.sessions.begin() as db:
        reset(db, me["email"], NewPassword(password=secret, confirm_password=secret))
    assert (await api.get(stats)).status_code == 401
    login = await api.post(
        root + "auth/login",
        json={"email": me["email"], "password": secret, "remember": False},
    )
    assert (
        login.status_code == 200
        and "max-age" not in login.headers["set-cookie"].lower()
    )
