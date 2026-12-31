from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response

from app.api.documents import Database, Owner, owned
from app.workers.embeddings import job_for, snapshot

router = APIRouter(prefix="/documents", tags=["Embeddings"])


@router.get("/{document_id}/embeddings")
def status(document_id: UUID, owner: Owner, db: Database, request: Request):
    doc = owned(db, owner.id, document_id)
    return snapshot(db, doc, request.app.state.settings, job_for(db, doc.id))


@router.post("/{document_id}/embeddings/reprocess")
def reprocess(
    document_id: UUID, owner: Owner, db: Database, request: Request, response: Response
):
    doc = owned(db, owner.id, document_id, lock=True)
    job = job_for(db, doc.id, True)
    if not job or doc.status != "ready":
        raise HTTPException(409)
    state = snapshot(db, doc, request.app.state.settings, job)
    if state["status"] in ("outdated", "failed"):
        job.status = "pending"
        job.started_at = job.finished_at = job.error_code = None
        state.update(status="pending", error_code=None)
    if state["status"] in ("pending", "running"):
        response.status_code = 202
    return state
