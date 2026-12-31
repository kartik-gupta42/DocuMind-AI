"""Owner-scoped candidate retrieval, rank fusion and optional pair scoring."""

import logging
from threading import BoundedSemaphore

from fastapi import HTTPException
from sqlalchemy import func, select

from app.ml import reranker
from app.ml.encoder import encode, encoder
from app.ml.lexical_v1 import STOP, phrase_text, words
from app.models import Document, DocumentChunk, DocumentPage, ProcessingJob
from app.models.vectors import MODEL, REVISION
from app.repositories.embeddings import nearest
from app.repositories.keywords import keywords
from app.schemas.search import Results
from app.storage.files import MIME

log = logging.getLogger(__name__)
slots = BoundedSemaphore(3)


def fuse(semantic, lexical, mode, k):
    pool = {}
    for rank, hit in enumerate(semantic, 1):
        pool[hit.chunk_id] = {"cosine": 1 - float(hit.distance), "semantic_rank": rank}
    for rank, hit in enumerate(lexical, 1):
        pool.setdefault(hit.id, {}).update(
            bm25=hit.score, keyword_rank=rank, phrase_match=hit.exact
        )
    if mode == "hybrid":
        for item in pool.values():
            item["rrf"] = sum(
                1 / (k + item[name])
                for name in ("semantic_rank", "keyword_rank")
                if name in item
            )
        return dict(
            sorted(pool.items(), key=lambda pair: (-pair[1]["rrf"], str(pair[0])))
        )
    return pool


def search(db, owner, body, settings):
    if not slots.acquire(blocking=False):
        raise HTTPException(429)
    try:
        return retrieve(db, owner, body, settings)
    finally:
        slots.release()


def retrieve(db, owner, body, settings):
    scope = body.document_id
    filters = [Document.owner_id == owner]
    if scope is not None:
        filters.append(Document.id == scope)
        if db.scalar(select(Document.id).where(*filters)) is None:
            raise HTTPException(404)
    media = MIME.get(body.file_type)
    if media:
        filters.append(Document.media_type == media)
    jobs = select(ProcessingJob.id).where(
        ProcessingJob.document_id == Document.id,
        ProcessingJob.kind.in_(["extract", "understand", "embed"]),
        ProcessingJob.status.in_(["running", "pending"]),
    )
    pending = db.scalar(
        select(func.count()).select_from(Document).where(*filters, jobs.exists())
    )
    limit = body.top_k or settings.search_top_k
    cap = settings.search_candidates
    threshold = (
        body.min_similarity
        if body.min_similarity is not None
        else settings.search_min_similarity
    )
    query = body.query
    quoted = len(query) > 2 and query.startswith('"') and query.endswith('"')
    if quoted:
        query = query[1:-1].strip()
    tokens = words(query)
    terms = list(dict.fromkeys(t for t in tokens if t not in STOP))
    if quoted or not terms:
        terms = list(dict.fromkeys(tokens))
    phrase = phrase_text(query)
    mode = body.mode
    warnings = []
    semantic = []
    lexical = []
    if mode != "semantic":
        lexical = keywords(
            db, owner, scope, terms, phrase, quoted, cap, body.page_number, media
        )
    if mode != "keyword":
        try:
            model = encoder(settings.embedding_dir)
            vector = encode(model, [query], query=True)[0].tolist()
        except Exception as exc:  # noqa: BLE001 - isolate local model failures
            log.warning("Query encoder unavailable (%s)", type(exc).__name__)
            if mode == "semantic":
                raise HTTPException(503) from None
            mode = "keyword"
            warnings.append("Semantic model unavailable. Showing keyword results.")
        else:
            candidates = nearest(
                db,
                owner_id=owner,
                model_name=MODEL,
                revision=REVISION,
                vector=vector,
                limit=cap,
                document_id=scope,
                page_number=body.page_number,
                phrase=phrase if quoted else None,
                media_type=media,
                ready_only=True,
            )
            semantic = [row for row in candidates if 1 - row.distance >= threshold]
    pool = fuse(semantic, lexical, mode, settings.search_rrf_k)
    # Rerank the same leading window on every page before slicing.
    end = body.offset + limit
    keys = list(pool)
    has_more = len(keys) > end
    window_size = settings.search_rerank_count if body.rerank else 0
    start = 0 if body.offset < window_size else body.offset
    keys = keys[start : max(end, window_size)]
    rows = {}
    if keys:
        query_rows = (
            select(
                Document.id, Document.filename, DocumentPage.page_number, DocumentChunk
            )
            .select_from(Document)
            .join(Document.pages)
            .join(DocumentPage.chunks)
            .where(*filters, Document.status == "ready", DocumentChunk.id.in_(keys))
        )
        for uid, name, page, c in db.execute(query_rows):
            item = pool[c.id]
            method = (
                "hybrid"
                if "bm25" in item and "cosine" in item
                else "keyword"
                if "bm25" in item
                else "semantic"
            )
            rows[c.id] = {
                **item,
                "method": method,
                "document_id": uid,
                "filename": name,
                "page_number": page,
                "chunk_id": c.id,
                "position": c.position,
                "heading": c.heading,
                "chunk_text": c.content,
                "start_offset": c.start_offset,
                "end_offset": c.end_offset,
                "citation": f"{name} · Page {page}",
            }
    hits = [rows[key] for key in keys if key in rows]
    reranked = False
    if hits and body.rerank and start == 0:
        window = hits[: settings.search_rerank_count]
        try:
            scores = reranker.scores(
                settings.reranker_dir, query, [r["chunk_text"] for r in window]
            )
        except Exception as exc:  # noqa: BLE001 - preserve the original ranking
            log.warning("Pair scoring unavailable (%s)", type(exc).__name__)
            warnings.append("Reranker unavailable. Showing original ranking.")
        else:
            for row, score in zip(window, scores, strict=True):
                row["rerank_score"] = score
            hits[: len(window)] = sorted(window, key=lambda row: -row["rerank_score"])
            reranked = True
    page = hits[body.offset - start : end - start]
    output = [{**item, "rank": rank} for rank, item in enumerate(page, body.offset + 1)]
    log.info("search mode=%s returned=%d reranked=%s", mode, len(output), reranked)
    return Results(
        mode=body.mode,
        effective_mode=mode,
        terms=terms,
        reranked=reranked,
        pending=pending,
        warnings=warnings,
        offset=body.offset,
        has_more=has_more,
        results=output,
    )
