from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from app.api.documents import Database, Owner, owned
from app.models import Document, GraphEntity, ProcessingJob
from app.services.graph_query import edges, nodes, view

router = APIRouter(prefix="/graph", tags=["Knowledge graph"])


@router.get("")
def graph(
    db: Database,
    owner: Owner,
    q: str = Query("", max_length=120, pattern=r"^[^\x00-\x1f]*$"),
    kind: str | None = Query(None, max_length=32, pattern=r"^[A-Za-z ]+$"),
    document_id: UUID | None = None,
    entity_id: UUID | None = None,
    offset: int = Query(0, ge=0, le=1000000),
):
    uid = owner.id
    if document_id:
        owned(db, uid, document_id)
    if entity_id:
        node = db.scalar(
            select(GraphEntity).where(
                GraphEntity.owner_id == uid, GraphEntity.id == entity_id
            )
        )
        if not node:
            raise HTTPException(404)
        initial = [node]
    else:
        initial = nodes(db, uid, q.strip(), kind, document_id, offset)
    rows = edges(db, uid, [n.id for n in initial[:60]], document_id, limit=301)
    if entity_id and not rows:
        raise HTTPException(404)
    jobs = (
        select(func.count())
        .select_from(ProcessingJob)
        .join(Document)
        .where(
            Document.owner_id == uid,
            ProcessingJob.kind.in_(["understand", "extract"]),
            ProcessingJob.status.in_(["running", "pending"]),
        )
    )
    if document_id:
        jobs = jobs.where(Document.id == document_id)
    result = view(rows[:300], initial[:60])
    result.update(
        more=len(initial) > 60,
        truncated=len(rows) > 300,
        pending=db.scalar(jobs),
        kinds=list(
            db.scalars(
                select(GraphEntity.kind)
                .where(GraphEntity.owner_id == uid)
                .distinct()
                .order_by(GraphEntity.kind)
            )
        ),
    )
    return result
