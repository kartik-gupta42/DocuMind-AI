"""Actual uploads, PostgreSQL, analysis, graph, embeddings and conversation persistence."""

import json
import os
from io import BytesIO
from threading import Event
from uuid import uuid4

import pytest
from docx import Document as Word

from app.main import create_app
from app.ml.graph import detect, normalize
from app.models import Document
from app.services.graph_index import index_document
from app.workers.embeddings import embed_next
from tests.test_documents import client, register
from tests.test_embeddings import process
from tests.test_reports import pages

ROOT = "/api/v1/graph"
CHAT = "/api/v1/conversations"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def test_conservative():
    assert ("Event", "Annual Summit") in detect("Event: Annual Summit", [])[0].values()
    for line in [
        "Alice Smith does not work for Orion Labs.",
        "If Alice Smith works for Orion Labs.",
        "Alice Smith works for Orion Labs?",
        "This paper might use Random Forest.",
        "This paper does not use Random Forest.",
        "Project Atlas and Python.",
        "Orion Labs and Delhi.",
        "We use Random Forest only if approved.",
    ]:
        assert not detect(line, [])[1]
    assert normalize(" Cafe\u0301  Paris ") == normalize("CAFÉ Paris")
    mentions, _ = detect("Adobe Illustrator (AI)", [])
    assert not mentions
    text = "Cafe\u0301: Natural  Language\tProcessing"
    mentions, _ = detect(text, [])
    assert mentions[(7, len(text))] == ("Technology", "Natural Language Processing")


async def conversation(api):
    cid = (await api.post(CHAT, json={"title": "Evidence"})).json()["id"]

    async def ask(query, ids=None):
        r = await api.post(
            CHAT + "/" + cid + "/messages",
            json={"question": query, "document_ids": ids or []},
        )
        assert r.status_code == 200, r.status_code
        event = json.loads(r.text.splitlines()[-1])
        assert event["event"] == "done", event["data"]
        return event["data"][-1]

    ask.path = CHAT + "/" + cid + "/messages"
    return ask


def samples():
    return pages(
        [
            "Artificial Intelligence (AI) and Natural Language Processing (NLP).",
            "Alice Smith works for Orion Labs. Orion Labs is located in Delhi.\nThis paper uses Random Forest. This study uses MNIST.\nProject Atlas uses Python. Project Atlas is related to PyTorch.",
        ]
    )


async def setup(workspace):
    app, api = workspace
    uid, path = await process(app, api, "atlas.pdf", samples())
    assert embed_next(app, Event(), uid)
    assert (
        await api.patch(path + "/category", json={"category": "Research Paper"})
    ).status_code == 200
    return uid


@pytest.mark.postgres
@pytest.mark.anyio
async def test_graph(workspace):
    app, api = workspace
    assert (await api.get(ROOT)).json()["nodes"] == []
    uid = await setup(workspace)
    r = await api.get(ROOT)
    assert r.status_code == 200
    data = r.json()
    names = {n["id"]: n["name"] for n in data["nodes"]}
    facts = {
        (names[e["source"]], e["kind"], names[e["target"]])
        for e in data["edges"]
        if e["kind"] != "MENTIONS"
    }
    expected = {
        ("Alice Smith", "WORKS_FOR", "Orion Labs"),
        ("Orion Labs", "LOCATED_IN", "Delhi"),
        ("atlas.pdf", "USES", "Random Forest"),
        ("atlas.pdf", "USES", "MNIST"),
        ("Project Atlas", "USES", "Python"),
        ("Project Atlas", "RELATED_TO", "PyTorch"),
    }
    print("Explicit edges", len(facts), "expected", len(expected))
    assert facts == expected
    assert all(
        e["evidence"][0]["page_number"] == 2
        for e in data["edges"]
        if e["kind"] != "MENTIONS"
    )
    for query in [
        "AI",
        "कृत्रिम बुद्धिमत्ता",
        "Artificial Intelligence",
        "NLP",
        "प्राकृतिक भाषा प्रसंस्करण",
    ]:
        scoped = (await api.get(ROOT, params={"q": query, "kind": "Technology"})).json()
        assert len(scoped["edges"]) == 1
        assert len(scoped["edges"][0]["evidence"]) == 2
    if not os.environ.get("DOCUMIND_TEST_LLM"):
        app.state.settings = app.state.settings.model_copy(
            update={"llm_local": True, "llm_base_url": "http://127.0.0.1:1/v1"}
        )
    ask = await conversation(api)
    assert (await ask("Which documents mention Unknown Name?"))["insufficient"]
    assert (
        await ask("What relationship exists between Alice Smith and Missing Labs?")
    )["insufficient"]
    entity = next(k for k, v in names.items() if v == "Alice Smith")
    assert (await api.get(ROOT, params={"entity_id": entity})).status_code == 200
    assert (await api.get(ROOT, params={"entity_id": uuid4()})).status_code == 404
    assert (await api.get(ROOT, params={"q": "x" * 121})).status_code == 422
    with app.state.sessions.begin() as db:
        index_document(db, db.get(Document, uid))
    restarted = create_app(app.state.settings)
    try:
        async with client(restarted) as again:
            again.cookies.update(api.cookies)
            assert (await again.get(ROOT)).json() == data
    finally:
        restarted.state.engine.dispose()
    async with client(app) as other:
        assert (await other.get(ROOT)).status_code == 401
        await register(other)
        assert not (await other.get(ROOT)).json()["nodes"]
        for params in [{"entity_id": entity}, {"document_id": uid}]:
            assert (await other.get(ROOT, params=params)).status_code == 404
    assert (await api.delete("/api/v1/documents/" + str(uid))).status_code == 204
    empty = (await api.get(ROOT)).json()
    assert not empty["edges"] and not empty["kinds"]


@pytest.mark.postgres
@pytest.mark.anyio
async def test_bilingual_chat(workspace):
    app, api = workspace
    uid = await setup(workspace)
    doc = Word()
    doc.add_paragraph("यह अध्ययन रैंडम फॉरेस्ट का उपयोग करता है।")
    doc.add_paragraph("कृत्रिम बुद्धिमत्ता और एनएलपी।")
    doc.add_paragraph("संगठन: दिल्ली विश्वविद्यालय")
    doc.add_paragraph("Orion Lab is located in Delhi.")
    out = BytesIO()
    doc.save(out)
    hindi, path = await process(app, api, "study.docx", out.getvalue())
    assert embed_next(app, Event(), hindi)
    await api.patch(path + "/category", json={"category": "Research Paper"})
    scoped = (await api.get(ROOT, params={"document_id": hindi, "q": "AI"})).json()
    assert any(
        x["quote"] == "कृत्रिम बुद्धिमत्ता" for e in scoped["edges"] for x in e["evidence"]
    )
    if not os.environ.get("DOCUMIND_TEST_LLM"):
        app.state.settings = app.state.settings.model_copy(
            update={"llm_local": True, "llm_base_url": "http://127.0.0.1:1/v1"}
        )
    ask = await conversation(api)
    result = await ask("Which research papers use the same algorithm?")
    assert {c["document_id"] for c in result["citations"]} == {str(uid), str(hindi)}
    assert all(c["relationship"] == "USES" for c in result["citations"])
    assert (await ask("Which papers use the same algorithm?", [str(uid)]))[
        "insufficient"
    ]
    assert (
        "Orion Labs"
        in (await ask("Which organizations are mentioned in my documents?"))["content"]
    )
    assert (
        "Python"
        in (await ask("Which technologies are related to Project Atlas?"))["content"]
    )
    mixed = await ask("Which documents mention \u090f\u0906\u0908?")
    assert {c["document_id"] for c in mixed["citations"]} == {str(uid), str(hindi)}
    assert "\u0909\u0932\u094d\u0932\u0947\u0916" in mixed["content"]
    mention = await ask("Which documents mention Alice Smith?")
    assert "atlas.pdf" in mention["content"] and "study.docx" not in mention["content"]
    assert "का उपयोग" in (await ask("समान एल्गोरिदम का उपयोग कौन करता है?"))["content"]
    assert (
        "works for"
        in (await ask("What relationship exists between Alice Smith and Orion Labs?"))[
            "content"
        ]
    )
    if os.environ.get("DOCUMIND_TEST_LLM") == "1":
        answer = await ask(
            "Explain the relationship between Alice Smith and Orion Labs."
        )
        assert answer["citations"] and answer["citations"][0]["page_number"] == 2
        assert "Orion" in answer["content"]
        print("Live graph generation", answer["content"])

    assert (await api.delete("/api/v1/documents/" + str(uid))).status_code == 204
    history = (await api.get(ask.path)).json()
    assert all(
        c["document_id"] != str(uid)
        for row in history
        for c in row.get("citations", [])
    )
    assert any("removed or reindexed" in row["content"] for row in history)
    assert (await api.get(ask.path + "/" + mention["id"] + "/citations")).json() == []
