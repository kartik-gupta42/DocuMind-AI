import math
from threading import Event
from types import SimpleNamespace as Row

import pymupdf
import pytest

from app.services.search import fuse
from app.workers.embeddings import embed_next
from tests.test_documents import client, register
from tests.test_embeddings import document_file, process

URL = "/api/v1/search"
pytestmark = [pytest.mark.postgres, pytest.mark.anyio]


@pytest.fixture
def anyio_backend():
    return "asyncio"


def paper():
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text(
            (30, 90), "University admission committee and student scholarships."
        )
        pdf.new_page().insert_text(
            (30, 90), "Commercial invoice. Vendor invoice total: 742 dollars."
        )
        return pdf.tobytes()


async def indexed(workspace):
    app, api = workspace
    uid, _ = await process(app, api, "expenses.pdf", paper())
    assert embed_next(app, Event(), uid)
    return str(uid)


async def test_validation_and_isolation(workspace):
    app, api = workspace
    for payload in (
        {"query": ""},
        {"query": "..."},
        {"query": "  "},
        {"query": "abc" * 200},
        {"query": "x " * 33},
        {"query": "ok", "top_k": 0},
        {"query": "ok", "offset": -1},
        {"query": "ok", "offset": 200},
        {"query": "ok", "offset": True},
        {"query": "ok", "file_type": "exe"},
        {"query": "ok", "mode": "rag"},
        {"query": "q", "document_id": "bad"},
        {"query": "a", "owner_id": "1"},
        {"query": "q", "min_similarity": 2},
        {"query": "q", "rerank": "yes"},
    ):
        assert (await api.post(URL, json=payload)).status_code == 422
    uid = await indexed(workspace)
    async with client(app) as other:
        assert (await other.post(URL, json={"query": "invoice"})).status_code == 401
        await register(other)
        for mode in ("semantic", "keyword", "hybrid"):
            body = {"mode": mode, "query": "invoice", "min_similarity": -1}
            assert (
                await other.post(URL, json={**body, "document_id": uid})
            ).status_code == 404
            assert (await other.post(URL, json=body)).json()["results"] == []
        other.headers.pop("x-documind-csrf")
        assert (await other.post(URL, json=body)).status_code == 403


async def test_search_pipeline(workspace):
    app, api = workspace
    uid = await indexed(workspace)
    water, _ = await process(app, api, "water.docx", document_file())
    assert embed_next(app, Event(), water)

    async def run(query, mode="hybrid", **kwargs):
        result = await api.post(URL, json={"query": query, "mode": mode, **kwargs})
        assert result.status_code == 200, result.text[:100]
        return result.json()

    for method in ["semantic", "keyword", "hybrid"]:
        opts = {"min_similarity": -1, "file_type": "pdf", "rerank": True}
        term = "university invoice"
        whole = await run(term, method, **opts)
        first = await run(term, method, **opts, top_k=1)
        second = await run(term, method, **opts, top_k=1, offset=1)
        assert first["has_more"] and not second["has_more"] and second["offset"] == 1
        combined = first["results"] + second["results"]
        assert [h["rank"] for h in combined] == [1, 2]
        assert {h["document_id"] for h in combined} == {uid}
        assert [h["chunk_id"] for h in combined] == [
            h["chunk_id"] for h in whole["results"]
        ]
        assert not (await run(term, method, file_type="png", min_similarity=-1))[
            "results"
        ]
        assert not (await run(term, method, offset=199))["results"]
        assert not (
            await run(
                "invoice", method, document_id=uid, page_number=3, min_similarity=-1
            )
        )["results"]
        filtered = (
            await run(
                "invoice", method, document_id=uid, page_number=2, min_similarity=-1
            )
        )["results"]
        assert filtered and all(h["page_number"] == 2 for h in filtered)
    exact = await run('"VENDOR, Invoice"', "keyword")
    assert len(exact["results"]) == 1
    hit = exact["results"][0]
    assert hit["phrase_match"] and hit["bm25"] > 0 and hit["keyword_rank"] == 1
    assert (
        hit["document_id"] == uid
        and hit["page_number"] == 2
        and hit["filename"] == "expenses.pdf"
    )
    assert hit["end_offset"] - hit["start_offset"] == len(hit["chunk_text"])
    assert hit["citation"] == "expenses.pdf · Page 2"
    assert not (await run('"invoice vendor"', "keyword"))["results"]
    assert not (await run("invoice", "keyword", document_id=str(water)))["results"]
    assert (await run("सिंचाई", "keyword"))["results"][0]["document_id"] == str(water)
    ranked = await run("water for farmers", "semantic", top_k=1, min_similarity=-1)
    assert len(ranked["results"]) == 1 and ranked["results"][0]["document_id"] == str(
        water
    )
    assert not (await run("random unrelated", "semantic", min_similarity=1))["results"]
    hybrid = await run("invoice", min_similarity=-1, document_id=uid)
    hits = hybrid["results"]
    assert len({h["chunk_id"] for h in hits}) == len(hits) == 2
    assert all(h["document_id"] == uid for h in hits)
    assert hits[0]["bm25"] and hits[0]["cosine"] and hits[0]["rrf"]
    reranked = await run("बिल की कुल राशि", rerank=True, min_similarity=-1)
    assert reranked["reranked"] and not reranked["warnings"]
    scores = [h["rerank_score"] for h in reranked["results"]]
    assert all(math.isfinite(n) for n in scores) and scores == sorted(
        scores, reverse=True
    )
    assert all(h["semantic_rank"] for h in reranked["results"])


async def test_model_failure(workspace, tmp_path):
    app, api = workspace
    await indexed(workspace)
    initial = (await api.post(URL, json={"query": "invoice"})).json()
    app.state.settings = app.state.settings.model_copy(
        update={"reranker_dir": tmp_path}
    )
    response = (await api.post(URL, json={"query": "invoice", "rerank": True})).json()
    assert response["warnings"] and not response["reranked"]
    assert response["results"] == initial["results"]
    app.state.settings = app.state.settings.model_copy(
        update={"embedding_dir": tmp_path}
    )
    fallback = (await api.post(URL, json={"query": "invoice"})).json()
    assert (
        fallback["warnings"]
        and fallback["effective_mode"] == "keyword"
        and fallback["results"]
    )
    assert (
        await api.post(URL, json={"query": "invoice", "mode": "semantic"})
    ).status_code == 503


async def test_rank_fusion():
    merged = fuse(
        [Row(chunk_id="a", distance=0.05), Row(chunk_id="b", distance=0.2)],
        [Row(id="b", score=0.01, exact=True), Row(id="c", score=0.001, exact=False)],
        "hybrid",
        60,
    )
    assert list(merged) == ["b", "a", "c"]
    assert merged["b"]["rrf"] == pytest.approx(1 / 62 + 1 / 61)


def test_retrieval_metrics():
    from tests.evaluate_search import metrics

    scores = metrics(["miss", "miss", "hit", "other"], ["hit", "other"], 2)
    assert scores["precision"] == scores["recall"] == scores["rr"] == 0.5
    assert scores["ndcg"] == pytest.approx(1 / (1 + math.log2(3)))
    assert not any(metrics([], ["hit"], 3).values())
