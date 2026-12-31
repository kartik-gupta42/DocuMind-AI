"""Explicit small benchmark. Labels were chosen from the fixture texts, not model outputs."""

import json
from itertools import combinations
from pathlib import Path
from time import perf_counter

import pytest

from tests.test_reports import generate, pages, upload


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.postgres
@pytest.mark.anyio
async def test_metrics(workspace):
    _, api = workspace
    lines = [
        "The Atlas study began in 2023.",
        "The objective is to reduce energy consumption.",
        "The method uses regression on 800 records.",
        "The results show a 16 percent decrease in energy consumption.",
        "The limitation is the small sample size.",
        "The limitation is the small sample size.",
        "Future work will include field trials.",
        "The total cost was 4500 dollars.",
    ]
    labels = [
        "reduce energy consumption",
        "800 records",
        "16 percent",
        "small sample",
        "field trials",
        "4500 dollars",
    ]
    uid = await upload(workspace, "atlas-study.pdf", pages(lines))
    report = {}
    for mode in ["short", "detailed", "executive", "points", "pages", "sections"]:
        started = perf_counter()
        _, data = await generate(api, [uid], mode)
        elapsed = perf_counter() - started
        doc = data["documents"][0]
        rows = doc["overview"]
        texts = [x["text"] for x in rows]
        report[mode] = {
            "overview_sentences": len(rows),
            "coverage_hits": sum(any(key in text for text in texts) for key in labels),
            "label_count": len(labels),
            "exact_duplicate_count": len(texts) - len(set(texts)),
            "matched_citations": sum(
                x["document_id"] == uid
                and x["filename"] == "atlas-study.pdf"
                and x["text"] == x["quote"] == lines[x["page_number"] - 1]
                for x in rows
            ),
            "seconds": round(elapsed, 4),
        }
        assert report[mode]["matched_citations"] == len(rows)
        assert len(texts) == len(set(texts))
    ids = []
    for i, (year, value, unit) in enumerate(
        [(2025, 12, "GB"), (2025, 16, "GB"), (2026, 18, "GB"), (2025, 16, "kg")]
    ):
        ids.append(
            await upload(
                workspace,
                f"capacity-{i}.pdf",
                pages([f"In {year} the Atlas storage capacity was {value} {unit}."]),
            )
        )
    started = perf_counter()
    _, result = await generate(api, ids, "comparison")
    flagged = {
        (x["document_id"], y["document_id"])
        for x, y in result["comparison"]["conflicts"]
    }
    expected = {(ids[0], ids[1])}
    report["comparison"] = {
        "correct_pairs": sum(
            (pair in flagged) == (pair in expected) for pair in combinations(ids, 2)
        ),
        "pairs": 6,
        "true_positive": len(flagged & expected),
        "false_positive": len(flagged - expected),
        "seconds": round(perf_counter() - started, 4),
    }
    assert flagged == expected
    Path("phase12-evaluation.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )


@pytest.mark.postgres
@pytest.mark.anyio
@pytest.mark.skipif(
    not Path(".cache/phase8/Research9.pdf").exists(),
    reason="Run the public corpus installer first",
)
async def test_public_paper(workspace):
    import pymupdf

    from app.services.rag import compact

    _, api = workspace
    path = Path(".cache/phase8/Research9.pdf")
    uid = await upload(workspace, "Research9.pdf", path.read_bytes())
    start = perf_counter()
    url, data = await generate(api, [uid], "detailed")
    elapsed = perf_counter() - start
    doc = data["documents"][0]
    with pymupdf.open(path) as paper:
        source = [compact(p.get_text("text", sort=True)) for p in paper]
    rows = doc["overview"]
    assert all(row["text"] in source[row["page_number"] - 1] for row in rows)
    assert doc["covered"] == len(source)
    exported = await api.get(url + "/pdf")
    with pymupdf.open(stream=exported.content, filetype="pdf") as pdf:
        assert len(pdf) > 1
        pdf[0].get_pixmap().save(".cache/phase12-paper.png")
    print(
        "Public paper pages, exact overview citations, seconds",
        len(source),
        len(rows),
        elapsed,
    )
