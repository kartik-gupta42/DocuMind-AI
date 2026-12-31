"""Real E5 + PostgreSQL, including page provenance and recovery."""

import itertools
from io import BytesIO
from pathlib import Path
from threading import Event
from uuid import UUID

import numpy as np
import pytest
from docx import Document as Word
from sqlalchemy import func, select, text

from app.core.config import Settings
from app.ml.chunking import split_page
from app.ml.encoder import encode, encoder
from app.models import Document, DocumentChunk, DocumentPage, Embedding, ProcessingJob
from app.models.vectors import DIMENSIONS, MODEL, REVISION
from app.repositories.embeddings import nearest
from app.workers.embeddings import embed_next, job_for
from app.workers.extraction import process_next
from app.workers.understanding import understand_next
from tests.test_documents import BASE, client, register, send


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module")
def model():
    return encoder(Settings().embedding_dir)


def test_page_windows(model):
    body = "Methods\n" + " ".join(
        f"Sentence {i} studies particle physics and energy." for i in range(30)
    )
    chunks, _ = split_page(body, model.tokenizer, 48, 8, ["Methods"])
    assert len(chunks) > 2
    assert chunks[0]["content"].endswith(".")
    assert chunks[-1]["end_offset"] == len(body)
    assert len({row["content"] for row in chunks}) == len(chunks)
    assert [c["position"] for c in chunks] == list(range(len(chunks)))
    for row in chunks:
        assert row["heading"] == "Methods"
        assert row["content"] == body[row["start_offset"] : row["end_offset"]]
    for prev, nxt in itertools.pairwise(chunks):
        assert (
            prev["start_offset"]
            < nxt["start_offset"]
            < prev["end_offset"]
            < nxt["end_offset"]
        )
    assert split_page(" \n ", model.tokenizer, 40, 5)[0] == []
    repeated = "The quick brown fox jumps over the lazy dog."
    width = len(model.tokenizer(repeated, add_special_tokens=False)["input_ids"])
    duplicates, _ = split_page(repeated + " " + repeated, model.tokenizer, width, 0)
    assert [item["content"] for item in duplicates] == [repeated]
    hindi = " ".join(f"यह परीक्षण वाक्य संख्या {i} है।" for i in range(15))
    windows, _ = split_page(hindi, model.tokenizer, 36, 0)
    assert len(windows) > 1 and windows[0]["content"].endswith("।")
    for item in windows:
        assert item["content"] == hindi[item["start_offset"] : item["end_offset"]]
    assert np.isfinite(encode(model, [c["content"] for c in windows], 2)).all()
    with pytest.raises(ValueError):
        Settings(chunk_size=64, chunk_overlap=48)


def test_cross_language(model):
    texts = [
        "सूर्य के चारों ओर पृथ्वी परिक्रमा करती है।",
        "किसानों को फसल की सिंचाई के लिए पानी चाहिए।",
        "रेलवे स्टेशन पर यात्री टिकट खरीदते हैं।",
    ]
    queries = [
        "Earth orbits the sun.",
        "Farmers need water to irrigate their crops.",
        "Buying a train ticket at the station.",
    ]
    v = encode(model, texts, 2)
    q = encode(model, queries, 2, query=True)
    assert q.shape == v.shape == (3, 384)
    assert np.allclose(np.linalg.norm(v, axis=1), 1, atol=1e-5)
    print("Hindi passages, English queries", np.round(q @ v.T, 4))
    assert (q @ v.T).argmax(axis=1).tolist() == [0, 1, 2]


def document_file():
    source = Word()
    source.add_heading("Water resources", 1)
    source.add_paragraph("किसानों को फसल की सिंचाई के लिए पानी चाहिए।")
    source.add_paragraph("Agriculture depends on irrigation.")
    stream = BytesIO()
    source.save(stream)
    return stream.getvalue()


async def process(app, api, name, data):
    result = await send(api, name, data)
    assert result.status_code == 201
    uid = UUID(result.json()["id"])
    assert process_next(app, Event(), uid)
    assert understand_next(app, uid)
    return uid, BASE + "/" + str(uid)


def get_vectors(db, uid):
    return db.execute(
        select(DocumentPage.page_number, DocumentChunk, Embedding)
        .select_from(DocumentPage)
        .join(DocumentChunk)
        .join(Embedding)
        .where(DocumentPage.document_id == uid)
        .order_by(DocumentPage.page_number, DocumentChunk.position)
    ).all()


@pytest.mark.postgres
@pytest.mark.anyio
async def test_index_queue_access_recovery(workspace, model, tmp_path):
    app, api = workspace
    uid, path = await process(app, api, "water.docx", document_file())
    url = path + "/embeddings"
    route = url + "/reprocess"
    assert (await api.get(url)).json()["status"] == "pending"
    for _ in range(2):
        assert (await api.post(route, json={})).status_code == 202
    assert embed_next(app, Event(), uid)
    initial = (await api.get(url)).json()
    assert initial["status"] == "completed", initial
    assert (
        initial["page_count"] == initial["chunk_count"] == initial["vector_count"] == 1
    )
    with app.state.sessions() as db:
        row = get_vectors(db, uid)[0]
        saved = row.Embedding.id
        owner = db.get(Document, uid).owner_id
        assert row.DocumentChunk.heading == "Water resources"
        assert "सिंचाई" in row.DocumentChunk.content
        assert len(row.Embedding.embedding) == row.Embedding.dimensions == DIMENSIONS
        assert (
            db.scalar(
                select(func.count())
                .select_from(ProcessingJob)
                .where(ProcessingJob.document_id == uid, ProcessingJob.kind == "embed")
            )
            == 1
        )
        assert "WHERE" in db.scalar(
            text(
                "SELECT indexdef FROM pg_indexes WHERE schemaname='documind' AND indexname='ix_embeddings_cosine'"
            )
        )
    assert (await api.post(route, json={})).json() == initial
    assert not embed_next(app, Event(), uid)
    async with client(app) as other:
        assert (await other.get(url)).status_code == 401
        await register(other)
        assert (await other.get(url)).status_code == 404
        assert (await other.post(route, json={})).status_code == 404
        other_id, other_path = await process(app, other, "same.docx", document_file())
        assert embed_next(app, Event(), other_id)
        with app.state.sessions() as db:
            q = encode(model, ["Water for crop irrigation"], query=True)[0].tolist()
            kwargs = {
                "owner_id": owner,
                "model_name": MODEL,
                "revision": REVISION,
                "vector": q,
            }
            hits = nearest(db, **kwargs)
            assert len(hits) == 1 and hits[0].id == uid
            assert nearest(db, document_id=other_id, **kwargs) == []
            assert nearest(db, **{**kwargs, "revision": "old"}) == []
            assert db.get(Embedding, saved) is not None
        assert (await other.delete(other_path)).status_code == 204
    original = app.state.settings
    app.state.settings = original.model_copy(
        update={"chunk_size": 160, "embedding_dir": tmp_path / "missing"}
    )
    assert (await api.get(url)).json()["status"] == "outdated"
    assert (await api.post(route, json={})).status_code == 202
    assert embed_next(app, Event(), uid)
    failed = (await api.get(url)).json()
    assert failed["status"] == "failed" and failed["error_code"] == "model_unavailable"
    assert (await api.get(path + "/extraction")).json()["pages"][0]["content"]
    with app.state.sessions() as db:
        assert db.get(Embedding, saved) is not None
    app.state.settings = original
    assert (await api.post(route, json={})).status_code == 202
    assert embed_next(app, Event(), uid)
    with app.state.sessions.begin() as db:
        row = get_vectors(db, uid)[0]
        row.Embedding.revision = "retired"
    assert (await api.get(url)).json()["status"] == "outdated"
    assert (await api.post(route, json={})).status_code == 202
    with app.state.sessions.begin() as db:
        job_for(db, uid).status = "running"
    assert embed_next(app, Event(), uid)
    assert (await api.get(url)).json()["vector_count"] == 1
    with app.state.sessions() as db:
        assert get_vectors(db, uid)[0].Embedding.revision == REVISION
    assert (await api.delete(path)).status_code == 204


@pytest.mark.postgres
@pytest.mark.anyio
async def test_real_pdf_retrieval(workspace, model):
    app, api = workspace
    data = Path(".cache/phase8")
    if not (data / "Certificate1.pdf").exists():
        pytest.skip("Prepare the public pilot corpus with python -m app.ml.corpus")
    docs = []
    for name in ["Certificate1", "Legal2", "Invoice2c"]:
        uid, path = await process(
            app, api, name + ".pdf", (data / (name + ".pdf")).read_bytes()
        )
        docs.append((uid, path))
        assert embed_next(app, Event(), uid)
        info = (await api.get(path + "/embeddings")).json()
        assert info["status"] == "completed", info
        print(name, info["page_count"], info["chunk_count"], info["vector_count"])
        with app.state.sessions() as db:
            source = db.get(Document, uid)
            owner = source.owner_id
            rows = get_vectors(db, uid)
            assert len(rows) == info["chunk_count"] == info["vector_count"]
            assert {n for n, _, _ in rows} == {
                p.page_number for p in source.pages if p.content.strip()
            }
            for n, c, e in rows:
                assert (
                    source.pages[n - 1].content[c.start_offset : c.end_offset]
                    == c.content
                )
                assert np.isclose(np.linalg.norm(e.embedding), 1)
            hit = nearest(
                db,
                owner_id=owner,
                document_id=uid,
                model_name=MODEL,
                revision=REVISION,
                vector=list(rows[0].Embedding.embedding),
                limit=1,
            )[0]
            assert abs(hit.distance) < 1e-5
    queries = [
        "Withholding tax on pensions and annuities",
        "An amendment to the disability insurance access act",
        "Invoice for vendor goods and services",
        "पेंशन पर कर की कटौती",
        "विकलांगता बीमा कानून में संशोधन",
        "विक्रेता की वस्तुओं और सेवाओं का बिल",
    ]
    with app.state.sessions() as db:
        ranking = []
        for vector in encode(model, queries, query=True):
            hit = nearest(
                db,
                owner_id=owner,
                model_name=MODEL,
                revision=REVISION,
                vector=vector.tolist(),
                limit=1,
            )[0]
            ranking.append([uid for uid, _ in docs].index(hit.id))
        print("Top documents EN/HI", ranking, "expected", [0, 1, 2] * 2)
        assert ranking == [0, 1, 2] * 2
        # Exercise index-eligible pgvector ordering on the same real passages.
        db.execute(text("SET LOCAL enable_seqscan=off"))
        ann = nearest(
            db,
            owner_id=owner,
            model_name=MODEL,
            revision=REVISION,
            vector=vector.tolist(),
            limit=1,
            approximate=True,
        )
        assert ann[0].id == docs[2][0]
    for _, path in docs:
        assert (await api.delete(path)).status_code == 204
