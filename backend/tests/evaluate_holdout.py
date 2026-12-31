"""Independent of the tuning queries in tests/data/search.json. Controlled QA fixtures."""

import json
from io import BytesIO
from pathlib import Path
from statistics import mean
from threading import Event
from time import perf_counter

import pytest
from docx import Document

from app.workers.embeddings import embed_next
from tests.evaluate_search import metrics
from tests.test_embeddings import process

CASES = [
    (
        "The marine biology team tracks coral reef bleaching and ocean temperatures.",
        "What do biologists measure around the reef?",
        "समुद्र के तापमान की निगरानी",
    ),
    (
        "A library card permits borrowing five printed books for fourteen days.",
        "How many books can a reader borrow?",
        "पुस्तकालय से किताबें उधार लेना",
    ),
    (
        "A solar inverter converts direct current into alternating current.",
        "Which equipment converts electricity from solar panels?",
        "सौर ऊर्जा और विद्युत धारा",
    ),
    (
        "रेलवे स्टेशन पर यात्रियों के लिए टिकट खिड़की सुबह खुलती है।",
        "यात्री रेल टिकट कहाँ खरीद सकते हैं?",
        "When does the railway ticket counter open?",
    ),
    (
        "बागवानी के लिए पौधों को नियमित पानी और धूप चाहिए।",
        "पौधों को धूप क्यों चाहिए?",
        "Sunlight for garden plants",
    ),
    (
        "अस्पताल में बच्चों का टीकाकरण सोमवार को होता है।",
        "बच्चों के टीके किस दिन लगते हैं?",
        "What day is the vaccination clinic?",
    ),
]


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.postgres
@pytest.mark.anyio
async def test_holdout(workspace):
    app, api = workspace
    docs = {}
    for i, (content, *_) in enumerate(CASES):
        doc = Document()
        doc.add_paragraph(content)
        stream = BytesIO()
        doc.save(stream)
        uid, _ = await process(app, api, f"evaluation-{i}.docx", stream.getvalue())
        assert embed_next(app, Event(), uid)
        docs[str(uid)] = i
    output = {}
    for mode in ("keyword", "semantic", "hybrid", "reranked"):
        rows = []
        for i, (_, same, cross) in enumerate(CASES):
            for query, language in [
                (same, "English" if i < 3 else "Hindi"),
                (cross, "Cross"),
            ]:
                start = perf_counter()
                response = await api.post(
                    "/api/v1/search",
                    json={
                        "query": query,
                        "top_k": 6,
                        "mode": mode if mode != "reranked" else "hybrid",
                        "rerank": mode == "reranked",
                    },
                )
                elapsed = (perf_counter() - start) * 1000
                assert response.status_code == 200
                result = response.json()
                assert not result["warnings"] and (
                    not result["results"] or result["reranked"] == (mode == "reranked")
                )
                ranking = [docs[h["document_id"]] for h in result["results"]]
                rows.append(
                    {
                        "language": language,
                        "expected": i,
                        "ranked": ranking,
                        "ms": elapsed,
                        **metrics(ranking, [i], 3),
                    }
                )
        output[mode] = {
            "cases": rows,
            "averages": {
                lang: {
                    k: round(mean(r[k] for r in rows if r["language"] == lang), 4)
                    for k in ("precision", "recall", "rr", "ndcg", "ms")
                }
                for lang in ["English", "Hindi", "Cross"]
            },
        }
    Path("holdout.json").write_text(json.dumps(output, indent=2))
