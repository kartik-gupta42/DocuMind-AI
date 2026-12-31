import io
from threading import Event
from uuid import UUID

import pymupdf
import pytest
from docx import Document as Word
from PIL import Image, ImageDraw, ImageFont

from app.models import Document
from app.workers.extraction import process_next
from tests.test_documents import BASE, client, register, sample, send

pytestmark = [pytest.mark.postgres, pytest.mark.anyio]


@pytest.fixture
def anyio_backend():
    return "asyncio"


def picture(ext, rotated=False):
    image = Image.new("RGB", (920, 210), "white")
    ImageDraw.Draw(image).text(
        (40, 55),
        "INVOICE TOTAL 4826",
        fill="black",
        font=ImageFont.truetype("arial.ttf", 62),
    )
    if rotated:
        image = image.rotate(90, expand=True)
    out = io.BytesIO()
    image.save(out, format=ext)
    return out.getvalue()


def pdf(scan=False):
    with pymupdf.open() as doc:
        doc.set_metadata({"title": "Research"})
        doc.new_page().insert_text((35, 55), "Digital introduction")
        if scan:
            page = doc.new_page(width=920, height=210)
            page.insert_image(page.rect, stream=picture("PNG"))
        else:
            doc.new_page().insert_text((30, 70), "Conclusion")
            doc.new_page()
        return doc.tobytes()


def word():
    doc = Word()
    doc.core_properties.author = "Reader"
    doc.add_heading("Budget", level=1)
    doc.add_paragraph("Start नमस्ते")
    table = doc.add_table(1, 2)
    table.cell(0, 0).text = "Travel"
    table.cell(0, 1).text = "845"
    doc.add_paragraph("End")
    stream = io.BytesIO()
    doc.save(stream)
    return stream.getvalue()


async def run(workspace, name, body):
    app, api = workspace
    upload = await send(api, name, body)
    assert upload.status_code == 201
    doc = upload.json()
    assert doc["status"] == "pending"
    path = BASE + "/" + doc["id"]
    assert process_next(app, Event(), UUID(doc["id"]))
    result = (await api.get(path + "/extraction")).json()
    assert result["status"] == "ready", result
    assert result["attempts"] == 1
    assert (await api.post(path + "/retry", json={})).status_code == 409
    assert (await api.get(path + "/download")).content == body
    assert (await api.delete(path)).status_code == 204
    assert (await api.get(path + "/extraction")).status_code == 404
    return result


async def test_digital(workspace):
    result = await run(workspace, "digital.pdf", pdf())
    assert result["metadata"]["title"] == "Research"
    assert [
        (p["page_number"], p["method"], p["content"], p["confidence"])
        for p in result["pages"]
    ] == [
        (1, "digital", "Digital introduction", None),
        (2, "digital", "Conclusion", None),
        (3, "blank", "", None),
    ]


async def test_word(workspace):
    result = await run(workspace, "budget.docx", word())
    assert result["metadata"]["author"] == "Reader"
    assert result["metadata"]["headings"] == ["Budget"]
    assert result["metadata"]["tables"] == 1
    assert result["pages"][0]["content"] == "Budget\n\nStart नमस्ते\n\nTravel\t845\n\nEnd"


@pytest.mark.parametrize("ext", ["png", "jpg", "pdf"])
async def test_ocr(workspace, ext):
    body = (
        pdf(True)
        if ext == "pdf"
        else picture("PNG" if ext == "png" else "JPEG", ext == "jpg")
    )
    result = await run(workspace, "invoice." + ext, body)
    page = result["pages"][-1]
    print(ext, page)
    if ext == "pdf":
        assert result["pages"][0]["method"] == "digital"
    assert page["page_number"] == (2 if ext == "pdf" else 1)
    assert page["method"] == "ocr" and 0 < page["confidence"] <= 1
    assert "INVOICE" in page["content"].upper() and "4826" in page["content"]


async def test_retry_private(workspace):
    app, api = workspace
    assert (await send(api, "broken.pdf", b"%PDF-invalid")).status_code == 422
    body = sample("pdf")
    info = (await send(api, "test.pdf", body)).json()
    uid = UUID(info["id"])
    path = BASE + "/" + str(uid)
    with app.state.sessions() as db:
        file = app.state.settings.storage_dir / db.get(Document, uid).storage_key
    moved = file.with_suffix(".held")
    file.rename(moved)
    try:
        assert process_next(app, Event(), uid)
    finally:
        moved.rename(file)
    state = (await api.get(path + "/extraction")).json()
    assert state["status"] == "failed" and state["error_code"] == "missing_resource"
    assert state["pages"] == []
    async with client(app) as other:
        assert (await other.get(path + "/extraction")).status_code == 401
        await register(other)
        assert (await other.post(path + "/retry", json={})).status_code == 404
        assert (await other.get(path + "/extraction")).status_code == 404
        assert (await api.post(path + "/retry", json={})).status_code == 202
        assert (await api.post(path + "/retry", json={})).status_code == 409
        assert process_next(app, Event(), uid)
        state = (await api.get(path + "/extraction")).json()
        assert state["status"] == "ready" and state["attempts"] == 2
        assert (await other.get(path + "/extraction")).status_code == 404
    assert (await api.get(path + "/download")).content == body
    assert (await api.delete(path)).status_code == 204


async def test_scan_only(workspace):
    with pymupdf.open() as doc:
        page = doc.new_page(width=920, height=210)
        page.insert_image(page.rect, stream=picture("PNG"))
        assert not page.get_text().strip()
        body = doc.tobytes()
    result = await run(workspace, "scan.pdf", body)
    page = result["pages"][0]
    print("scan-only", page)
    assert page["page_number"] == 1 and page["method"] == "ocr"
    assert "4826" in page["content"] and 0 < page["confidence"] <= 1
