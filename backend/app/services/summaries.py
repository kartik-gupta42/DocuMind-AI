"""Hierarchical extractive summaries with optional citation-checked synthesis."""

import re
from collections import Counter, defaultdict
from math import log, sqrt
from types import SimpleNamespace
from uuid import UUID

from pydantic import BaseModel, ValidationError

from app.ml.chunking import sections as page_sections
from app.ml.graph import ALIASES, normalize
from app.ml.lexical_v1 import STOP, words
from app.schemas.chat import Question
from app.schemas.search import SearchRequest
from app.services import rag
from app.services.provider import ChatCompletions, ProviderError, collect, configured
from app.services.search import search

SIGNAL = re.compile(
    r"\b(result|found|recommend|conclu|risk|objective|achiev|limitation|total|significant|increase|decrease)|निष्कर्ष|परिणाम",
    re.IGNORECASE,
)
SPLIT = re.compile(r"(?<=[.!?।])\s+|\n+")
NUMBER = re.compile(r"\d")
DATES = re.compile(r"\b(?:19|20)\d{2}\b|\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b")
MONEY = re.compile(r"[$₹€£]|\b(?:usd|inr|dollars?|euros?|rupees?)\b", re.IGNORECASE)


def passages(content, method, headings):
    """Fold PDF line wraps only where a sentence appears to continue."""
    if method == "digital":
        lines = []
        for line in content.splitlines():
            line = line.strip()
            if re.search(r"\S {3,}\S", line):
                # A column boundary is not evidence that the two clauses belong together.
                lines.extend(["", *re.split(r" {3,}", line), ""])
                continue
            if (
                line
                and lines
                and len(lines[-1]) >= 32
                and lines[-1] not in headings
                and line not in headings
                and lines[-1][-1] not in ".!?।:"
                and (line[0].islower() or lines[-1].endswith((",", "-")))
            ):
                lines[-1] += " " + line
            else:
                lines.append(line)
        content = "\n".join(lines)
    return SPLIT.split(content)


def tokens(text):
    return {
        normalize(ALIASES[w][1]) if w in ALIASES else w
        for w in words(text)
        if w not in STOP
    }


def choose(rows, limit):
    """Rank by local salience and novelty, restoring original reading order."""
    picked = []
    seen = set()
    candidates = []
    unique = set()
    for row in rows:
        key = row["text"].casefold()
        if key not in unique:
            candidates.append(row)
            unique.add(key)
    while candidates and len(picked) < limit:
        best = max(
            candidates,
            key=lambda r: (
                r["score"]
                * (1 - 0.65 * len(r["terms"] & seen) / max(1, len(r["terms"])))
            ),
        )
        candidates.remove(best)
        if any(
            len(best["terms"] & x["terms"]) / max(1, len(best["terms"] | x["terms"]))
            > 0.86
            and re.findall(r"\d+", best["text"]) == re.findall(r"\d+", x["text"])
            for x in picked
        ):
            continue
        seen.update(best["terms"])
        picked.append(best)
    return sorted(picked, key=lambda r: r["order"])


def public(row):
    return {
        k: v
        for k, v in row.items()
        if k not in {"score", "terms", "order", "labels", "heading"}
    }


def hierarchy(rows, limit):
    while len(rows) > 36:
        rows = [
            point
            for start in range(0, len(rows), 24)
            for point in choose(rows[start : start + 24], 8)
        ]
    return choose(rows, limit)


def summarize(db, doc, body, s):
    warnings = []
    ranks = {}
    if body.focus:
        result = search(
            db,
            doc.owner_id,
            SearchRequest(
                query=body.focus,
                document_id=doc.id,
                mode="hybrid",
                rerank=True,
                top_k=12,
            ),
            s,
        )
        ranks = {h.chunk_id: h.rank for h in result.results}
        warnings.extend(result.warnings)
        if not ranks:
            warnings.append(
                "No indexed match for this focus. Showing general coverage."
            )
    rows = []
    groups = defaultdict(list)
    facets = defaultdict(list)
    seen = set()
    pages = defaultdict(list)
    unindexed = []
    for page in doc.pages:
        number = page.page_number
        if not page.content.strip():
            warnings.append(f"Page {number} has no extracted text.")
            continue
        if (
            page.method == "ocr"
            and page.confidence is not None
            and page.confidence < 0.8
        ):
            warnings.append(f"Check low-confidence OCR on page {number}.")
        headings = {
            name
            for _, name in page_sections(
                page.content, set(doc.file_metadata.get("headings", []))
            )
        }
        if not page.chunks:
            unindexed.append(number)
        for chunk in page.chunks or [
            SimpleNamespace(content=page.content, id=None, heading=None)
        ]:
            section = chunk.heading or f"Page {number}"
            if rag.INJECTION.search(chunk.content):
                warnings.append(
                    f"Excluded a possible embedded instruction on page {number}."
                )
                continue
            for line in passages(chunk.content, page.method, headings):
                line = rag.compact(line)
                if line in headings:
                    section = line
                # Exact substrings keep even unpunctuated OCR within display budgets.
                for offset in range(0, len(line), 700):
                    text = line[offset : offset + 700].strip()
                    key = (number, text.casefold())
                    terms = tokens(text)
                    if not terms or key in seen:
                        continue
                    seen.add(key)
                    labels = {e.label for e in page.entities if e.value in text}
                    entry = {
                        "order": len(rows),
                        "text": text,
                        "quote": text,
                        "page_number": number,
                        "document_id": str(doc.id),
                        "filename": doc.filename,
                        "chunk_id": str(chunk.id) if chunk.id else None,
                        "heading": section,
                        "terms": terms,
                        "labels": labels,
                        "score": 1
                        + bool(SIGNAL.search(text))
                        + 0.5 * bool(NUMBER.search(text))
                        + 0.2 * bool(labels)
                        + (3 / ranks[chunk.id] if chunk.id in ranks else 0),
                    }
                    rows.append(entry)
                    pages[number].append(entry)
                    groups[section].append(entry)
                    if "Date" in labels or DATES.search(text):
                        facets["Important dates"].append(entry)
                    if "Money" in labels or MONEY.search(text):
                        facets["Monetary values"].append(entry)
                    if NUMBER.search(text):
                        facets["Figures"].append(entry)
        for entity in page.entities:
            if entity.label in {"Date", "Money"}:
                continue
            row = next((x for x in pages[number] if entity.value in x["quote"]), None)
            if row:
                label = "Terminology" if entity.label == "Keyword" else entity.label
                facets[label].append({**row, "text": entity.value})
    if unindexed:
        warnings.append(
            f"Using extracted text directly for {len(unindexed)} page(s) without indexed chunks."
        )
    if not rows:
        raise ValueError("No usable passages")
    df = Counter(t for x in rows for t in x["terms"])
    for x in rows:
        x["score"] += (
            sum(log(1 + df[t]) for t in x["terms"]) / sqrt(len(x["terms"])) / 4
        )
    for x in rows:
        if re.search(
            r"^\[\d+\]|\bdoi\.org/|\bISSN\b|^References\b", x["text"], re.IGNORECASE
        ):
            x["score"] *= 0.25
    if body.mode == "executive":
        for x in rows:
            if SIGNAL.search(x["text"]):
                x["score"] *= 2
    by_page = body.mode == "pages"
    parts = pages if by_page else groups
    sections = []
    candidates = []
    for title, items in parts.items():
        chosen = hierarchy(
            items, {"detailed": 12, "points": 8, "executive": 5}.get(body.mode, 3)
        )
        candidates.extend(chosen)
        sections.append(
            {
                "title": f"Page {title}" if by_page else title,
                "items": list(map(public, chosen)),
            }
        )
    limit = {"short": 3, "detailed": 12, "executive": 5, "points": 8}.get(body.mode, 6)
    top = hierarchy(candidates, limit)
    features = {}
    for label, items in facets.items():
        values = {}
        for x in items:
            values.setdefault(x["text"].casefold(), public(x))
        features[label] = list(values.values())[:30]
    return {
        "id": str(doc.id),
        "name": doc.filename,
        "pages": len(doc.pages),
        "covered": sum(bool(items) for items in pages.values()),
        "overview": list(map(public, top)),
        "sections": sections,
        "features": features,
        "warnings": list(dict.fromkeys(warnings)),
        "synthesis": [],
    }, rows


async def enhance(report, body, s):
    if not configured(s):
        report["warnings"].append("LLM unavailable. Showing the extractive summary.")
        return False
    inputs = [
        Source.model_validate({**item, "chunk_text": item["quote"]})
        for item in report["overview"]
        if item["chunk_id"]
    ]
    if not inputs:
        report["warnings"].append("AI synthesis requires indexed passages.")
        return False
    question = Question(
        question=body.focus or "Summarize the main findings and important facts.",
        task="summarize",
        document_ids=[report["id"]],
        style="detailed" if body.mode == "detailed" else "concise",
    )
    try:
        messages, sources = rag.prompt(question, [], inputs, s)
        if not sources:
            raise ProviderError("length")
        claims = {}
        async for raw in collect(ChatCompletions(s), messages, s.llm_timeout):
            claim = rag.bind(raw, sources)
            claims.setdefault(claim["text"].casefold(), claim)
        if not claims:
            raise ProviderError("insufficient")
        report["synthesis"] = list(claims.values())
        return True
    except (ProviderError, ValidationError, TimeoutError):
        report["warnings"].append(
            "Could not verify AI synthesis. Extracted highlights are available. Retry to regenerate."
        )
        return False


class Source(BaseModel):
    """Only the original source fields needed by the shared RAG contract."""

    document_id: UUID
    chunk_id: UUID
    chunk_text: str
    filename: str
    page_number: int
