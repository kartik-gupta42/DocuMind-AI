"""Independent transaction after extraction. Never mutate page text."""

import logging

from sqlalchemy import delete, func, select

from app.ml.classifier import predict
from app.ml.entities import analyze
from app.models import Document, DocumentPage, ExtractedEntity, ProcessingJob
from app.services.graph_index import index_document
from app.workers.embeddings import enqueue

log = logging.getLogger(__name__)


def understand_next(app, only=None):
    sessions = app.state.sessions
    settings = app.state.settings
    with sessions.begin() as leader:
        if not leader.scalar(select(func.pg_try_advisory_xact_lock(710049322))):
            return False
        with sessions.begin() as db:
            query = (
                select(ProcessingJob)
                .join(Document)
                .where(
                    ProcessingJob.kind == "understand",
                    ProcessingJob.status.in_(["pending", "running"]),
                    Document.status == "ready",
                )
            )
            if only:
                query = query.where(Document.id == only)
            job = db.scalar(
                query.order_by(ProcessingJob.created_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if job is None:
                return False
            job.status = "running"
            job.attempts += 1
            job.started_at = func.clock_timestamp()
            job_id, doc_id = job.id, job.document_id
            pages = db.execute(
                select(DocumentPage.id, DocumentPage.content)
                .where(DocumentPage.document_id == doc_id)
                .order_by(DocumentPage.page_number)
            ).all()
        try:
            category, confidence, version = predict(
                "\n".join(s for _, s in pages),
                settings.classifier_path,
                settings.classification_threshold,
            )
            spans = analyze(pages)
            with sessions.begin() as db:
                doc = db.get(Document, doc_id, with_for_update=True)
                if not doc:
                    return True
                job = db.get(ProcessingJob, job_id, with_for_update=True)
                if not job or job.status != "running":
                    return True
                doc.category = category
                doc.model_version = version
                doc.classification_confidence = confidence
                db.execute(
                    delete(ExtractedEntity).where(
                        ExtractedEntity.page_id.in_([pid for pid, _ in pages])
                    )
                )
                db.add_all(ExtractedEntity(**e) for e in spans)
                enqueue(db, doc_id)
                # A graph failure must not destroy successful extraction or analysis.
                try:
                    with db.begin_nested():
                        index_document(db, doc)
                except Exception as exc:  # noqa: BLE001
                    log.warning("Graph indexing failed (%s)", type(exc).__name__)
                job.status = "completed"
                job.finished_at = func.clock_timestamp()
                job.error_code = None
        except Exception as exc:  # noqa: BLE001 - contain model failures at the job boundary
            log.warning("Analysis job %s failed (%s)", job_id, type(exc).__name__)
            with sessions.begin() as db:
                job = db.get(ProcessingJob, job_id, with_for_update=True)
                if job and job.status == "running":
                    job.status = "failed"
                    job.finished_at = func.clock_timestamp()
                    job.error_code = "analysis_failed"
        return True
