from threading import Event
from uuid import UUID

import pymupdf
import pytest

from app.extraction.models import HINDI, ROOT
from app.workers.extraction import process_next
from tests.test_documents import send


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.skipif(
    not (ROOT / HINDI).is_dir(), reason="Install optional Devanagari OCR weights"
)
@pytest.mark.anyio
@pytest.mark.postgres
async def test_hindi_scan(workspace):
    app, api = workspace
    with pymupdf.open() as original:
        page = original.new_page(width=550, height=125)
        page.insert_htmlbox(
            (15, 10, 540, 120),
            "<div style='font-size:30pt'>भारत की राजधानी दिल्ली है</div>",
        )
        image = page.get_pixmap(matrix=pymupdf.Matrix(2, 2)).tobytes("png")
    with pymupdf.open() as doc:
        page = doc.new_page(width=550, height=125)
        page.insert_image(page.rect, stream=image)
        assert not page.get_text()
        result = await send(api, "hindi.pdf", doc.tobytes())
    assert result.status_code == 201
    uid = result.json()["id"]
    assert process_next(app, Event(), UUID(uid))
    result = (await api.get("/api/v1/documents/" + uid + "/extraction")).json()
    assert result["status"] == "ready"
    page = result["pages"][0]
    print(ascii(page["content"]), page["confidence"])
    assert (
        page["content"]
        == "\u092d\u093e\u0930\u0924 \u0915\u0940 \u0930\u093e\u091c\u0927\u093e\u0928\u0940 \u0926\u093f\u0932\u094d\u0932\u0940 \u0939\u0948"
    )
    assert (
        page["method"] == "ocr" and page["page_number"] == 1 and page["confidence"] > 0
    )
    assert "भारत" in page["content"] and "दिल्ली" in page["content"]
