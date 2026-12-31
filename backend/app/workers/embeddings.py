"""One durable embedding job per document, with atomic index replacement."""

import hashlib
import logging

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from app.ml.chunking import split_page
from app.ml.encoder import ModelUnavailable, encode, encoder
from app.models import Document, DocumentChunk, DocumentPage, Embedding, ProcessingJob
from app.models.vectors import DIMENSIONS, MODEL, REVISION

log = logging.getLogger(__name__)


def enqueue(db, doc_id):
    db.execute(
        insert(ProcessingJob)
        .values(document_id=doc_id, kind="embed")
        .on_conflict_do_nothing()
    )


def job_for(db, doc_id, lock=False):
    query = select(ProcessingJob).where(
        ProcessingJob.document_id == doc_id, ProcessingJob.kind == "embed"
    )
    return db.scalar(query.with_for_update() if lock else query)


def profile(settings, pages, headings):
    signature = (
        "v1",
        MODEL,
        REVISION,
        DIMENSIONS,
        settings.chunk_size,
        settings.chunk_overlap,
        headings,
        [(str(p.id), p.page_number, str(p.updated_at)) for p in pages],
    )
    return hashlib.sha256(repr(signature).encode()).hexdigest()


def current_vectors():
    return (
        Embedding.model_name == MODEL,
        Embedding.revision == REVISION,
        Embedding.dimensions == DIMENSIONS,
    )


def snapshot(db, doc, settings, job):
    pages = db.execute(
        select(DocumentPage.id, DocumentPage.page_number, DocumentPage.updated_at)
        .where(DocumentPage.document_id == doc.id)
        .order_by(DocumentPage.page_number)
    ).all()
    chunks, vectors = db.execute(
        select(func.count(DocumentChunk.id), func.count(Embedding.id))
        .select_from(DocumentPage)
        .join(DocumentChunk)
        .outerjoin(
            Embedding,
            (Embedding.chunk_id == DocumentChunk.id)
            & (Embedding.model_name == MODEL)
            & (Embedding.revision == REVISION)
            & (Embedding.dimensions == DIMENSIONS),
        )
        .where(DocumentPage.document_id == doc.id)
    ).one()
    expected = profile(settings, pages, doc.file_metadata.get("headings", []))
    status = job.status if job else "waiting"
    if status == "completed" and (
        job.index_profile != f"{expected}:{chunks}" or vectors != chunks
    ):
        status = "outdated"
    return {
        "status": status,
        "page_count": len(pages),
        "chunk_count": chunks,
        "vector_count": vectors,
        "model": MODEL,
        "revision": REVISION,
        "dimensions": DIMENSIONS,
        "error_code": job.error_code if job else None,
        "attempts": job.attempts if job else 0,
    }


def prepare(settings, pages, headings, cached, stop):
    model = encoder(settings.embedding_dir)
    rows = []
    heading = None
    for page in pages:
        chunks, heading = split_page(
            page.content,
            model.tokenizer,
            settings.chunk_size,
            settings.chunk_overlap,
            headings,
            heading,
        )
        rows.extend({"page_id": page.id, **chunk} for chunk in chunks)
    missing = list(
        dict.fromkeys(r["content"] for r in rows if r["content"] not in cached)
    )
    batch = settings.embedding_batch_size
    for i in range(0, len(missing), batch):
        if stop.is_set():
            return None
        texts = missing[i : i + batch]
        cached.update(zip(texts, encode(model, texts, batch), strict=True))
    return rows


def embed_next(app, stop, only=None):
    settings = app.state.settings
    sessions = app.state.sessions
    with sessions.begin() as leader:
        if not leader.scalar(select(func.pg_try_advisory_xact_lock(710049323))):
            return False
        with sessions.begin() as db:
            query = (
                select(ProcessingJob, Document)
                .join(Document)
                .where(
                    ProcessingJob.kind == "embed",
                    ProcessingJob.status.in_(["pending", "running"]),
                    Document.status == "ready",
                )
            )
            if only:
                query = query.where(Document.id == only)
            row = db.execute(
                query.order_by(ProcessingJob.updated_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            ).first()
            if not row:
                return False
            job, doc = row
            uid = doc.id
            job.started_at = func.clock_timestamp()
            job.attempts += 1
            attempt = job.attempts
            job.status = "running"
            pages = list(doc.pages)
            headings = doc.file_metadata.get("headings", [])
            key = profile(settings, pages, headings)
            cached = dict(
                db.execute(
                    select(DocumentChunk.content, Embedding.embedding)
                    .select_from(DocumentChunk)
                    .join(Embedding)
                    .join(DocumentPage)
                    .where(DocumentPage.document_id == uid, *current_vectors())
                ).all()
            )
        try:
            rows = prepare(settings, pages, headings, cached, stop)
            if rows is None or stop.is_set():
                return True
            with sessions.begin() as db:
                doc = db.get(Document, uid, with_for_update=True)
                job = job_for(db, uid, True)
                if (
                    not doc
                    or not job
                    or job.status != "running"
                    or job.attempts != attempt
                ):
                    return True
                if key != profile(
                    settings, doc.pages, doc.file_metadata.get("headings", [])
                ):
                    job.status = "pending"
                    return True
                db.execute(
                    delete(DocumentChunk).where(
                        DocumentChunk.page_id.in_([p.id for p in pages])
                    )
                )
                for row in rows:
                    chunk = DocumentChunk(**row)
                    chunk.embeddings.append(
                        Embedding(
                            model_name=MODEL,
                            revision=REVISION,
                            dimensions=DIMENSIONS,
                            embedding=cached[row["content"]],
                        )
                    )
                    db.add(chunk)
                job.index_profile = f"{key}:{len(rows)}"
                job.status = "completed"
                job.error_code = None
                job.finished_at = func.clock_timestamp()
        except Exception as exc:  # noqa: BLE001 - roll back partial writes and expose only safe codes
            log.warning("Index job failed (%s)", type(exc).__name__)
            with sessions.begin() as db:
                job = job_for(db, uid, True)
                if job and job.status == "running" and job.attempts == attempt:
                    job.status = "failed"
                    job.finished_at = func.clock_timestamp()
                    job.error_code = (
                        "model_unavailable"
                        if isinstance(exc, ModelUnavailable)
                        else "embedding_failed"
                    )
        return True
