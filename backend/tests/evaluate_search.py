"""Run explicitly with python -m pytest tests/evaluate_search.py -qs."""

import json
import math
from pathlib import Path
from statistics import mean
from threading import Event

import pymupdf
import pytest

from app.workers.embeddings import embed_next
from tests.test_embeddings import process


@pytest.fixture
def anyio_backend():
    return "asyncio"


def metrics(ranking, relevant, k):
    relevant = set(relevant)
    if not relevant or k < 1:
        raise ValueError("Missing relevance labels or invalid k")
    ranks = [n for n, item in enumerate(dict.fromkeys(ranking), 1) if item in relevant]
    hits = [n for n in ranks if n <= k]
    ideal = sum(1 / math.log2(n + 1) for n in range(1, min(k, len(relevant)) + 1))
    return {
        "precision": len(hits) / k,
        "recall": len(hits) / len(relevant),
        "rr": 1 / min(ranks) if ranks else 0,
        "ndcg": sum(1 / math.log2(n + 1) for n in hits) / ideal,
    }


@pytest.mark.postgres
@pytest.mark.anyio
async def test_evaluation(workspace):
    app, api = workspace
    params = json.loads(Path("tests/data/search.json").read_text(encoding="utf8"))
    docs = {}
    for name in params["documents"]:
        with (
            pymupdf.open(Path(".cache/phase8") / (name + ".pdf")) as original,
            pymupdf.open() as excerpt,
        ):
            excerpt.insert_pdf(original, from_page=0, to_page=min(1, len(original) - 1))
            content = excerpt.tobytes()
        uid, path = await process(app, api, name + ".pdf", content)
        assert embed_next(app, Event(), uid)
        state = (await api.get(path + "/embeddings")).json()
        assert state["status"] == "completed" and state["vector_count"] > 0
        docs[str(uid)] = name
    k = 3
    report = {
        "k": k,
        "chunk_depth": 20,
        "query_count": len(params["queries"]),
        "modes": {},
    }
    for name in ["semantic", "keyword", "hybrid", "hybrid_reranked"]:
        rows = []
        for query, labels in params["queries"]:
            assert set(labels) <= set(docs.values())
            rerank = name == "hybrid_reranked"
            response = await api.post(
                "/api/v1/search",
                json={
                    "query": query,
                    "mode": "hybrid" if rerank else name,
                    "top_k": 20,
                    "rerank": rerank,
                },
            )
            assert response.status_code == 200
            data = response.json()
            assert not data["warnings"] and (
                not data["results"] or data["reranked"] == rerank
            )
            order = list(
                dict.fromkeys(docs[hit["document_id"]] for hit in data["results"])
            )
            rows.append(
                {
                    "query": query,
                    "expected": labels,
                    "ranked": order,
                    **metrics(order, labels, k),
                }
            )
        averages = {
            key: mean(row[key] for row in rows)
            for key in ["precision", "recall", "rr", "ndcg"]
        }
        report["modes"][name] = {"mean": averages, "queries": rows}
        print(name, averages, flush=True)
    Path("phase10-evaluation.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
