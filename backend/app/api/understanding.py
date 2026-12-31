from typing import get_args
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.api.documents import Database, Owner, owned
from app.ml.classifier import Category
from app.models import DocumentPage, ExtractedEntity, ProcessingJob

router = APIRouter(prefix="/documents", tags=["Document understanding"])


class Correction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: Category | None


def analysis_job(db, doc):
    return db.scalar(
        select(ProcessingJob)
        .where(ProcessingJob.document_id == doc.id, ProcessingJob.kind == "understand")
        .order_by(ProcessingJob.created_at.desc())
        .limit(1)
    )


@router.get("/{document_id}/understanding")
def understanding(document_id: UUID, owner: Owner, db: Database):
    doc = owned(db, owner.id, document_id)
    job = analysis_job(db, doc)
    rows = db.execute(
        select(DocumentPage.page_number, ExtractedEntity)
        .join(ExtractedEntity)
        .where(DocumentPage.document_id == doc.id)
        .order_by(
            DocumentPage.page_number,
            ExtractedEntity.start_offset,
            ExtractedEntity.label,
        )
    )
    return {
        "status": job.status if job else "waiting",
        "category": doc.category,
        "override": doc.category_override,
        "confidence": doc.classification_confidence,
        "model_version": doc.model_version,
        "categories": get_args(Category),
        "entities": [
            {
                "label": e.label,
                "text": e.value,
                "confidence": e.confidence,
                "page": number,
                "start": e.start_offset,
                "end": e.end_offset,
            }
            for number, e in rows
        ],
    }


@router.patch("/{document_id}/category")
def correct(document_id: UUID, body: Correction, owner: Owner, db: Database):
    doc = owned(db, owner.id, document_id, lock=True)
    if doc.status != "ready":
        raise HTTPException(409)
    doc.category_override = body.category
    return {"override": body.category}


@router.post("/{document_id}/understanding/retry", status_code=202)
def retry(document_id: UUID, owner: Owner, db: Database):
    doc = owned(db, owner.id, document_id, lock=True)
    job = analysis_job(db, doc)
    if not job or job.status != "failed" or doc.status != "ready":
        raise HTTPException(409)
    job.status = "pending"
    job.started_at = job.finished_at = job.error_code = None
    return Response(status_code=202)
