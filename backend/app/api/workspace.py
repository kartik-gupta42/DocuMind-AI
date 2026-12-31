"""Owner-scoped insights, revision history, downloads and local operator controls."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StrictBool
from sqlalchemy import func, or_, select

from app.api.auth import revoke_all
from app.api.documents import Database, Owner, owned
from app.models import AuditLog, Document, ProcessingJob, User
from app.services.audit import record
from app.services.privacy import inspect_page

router = APIRouter(tags=["Workspace"])


@router.get("/analytics")
def analytics(request: Request, owner: Owner, db: Database):
    settings = request.app.state.settings
    condition = Document.owner_id == owner.id

    def counts(column):
        return dict(
            db.execute(
                select(column, func.count()).where(condition).group_by(column)
            ).all()
        )

    elapsed = func.extract(
        "epoch", ProcessingJob.finished_at - ProcessingJob.started_at
    )
    jobs = db.execute(
        select(
            ProcessingJob.kind, ProcessingJob.status, func.count(), func.avg(elapsed)
        )
        .join(Document)
        .where(condition)
        .group_by(ProcessingJob.kind, ProcessingJob.status)
        .order_by(ProcessingJob.kind, ProcessingJob.status)
    ).all()
    usage = dict(
        db.execute(
            select(AuditLog.action, func.count())
            .where(AuditLog.actor_id == owner.id, AuditLog.success)
            .group_by(AuditLog.action)
        ).all()
    )
    activity = db.scalars(
        select(AuditLog)
        .where(AuditLog.actor_id == owner.id)
        .order_by(AuditLog.created_at.desc())
        .limit(8)
    )
    return {
        "admin": owner.id == settings.admin_id,
        "quota": settings.storage_quota_bytes,
        "storage": db.scalar(select(func.sum(Document.size_bytes)).where(condition))
        or 0,
        "categories": counts(
            func.coalesce(Document.category_override, Document.category, "Unclassified")
        ),
        "statuses": counts(Document.status),
        "usage": usage,
        "jobs": [
            {
                "stage": k,
                "status": s,
                "count": n,
                "seconds": round(float(t), 2) if t is not None else None,
            }
            for k, s, n, t in jobs
        ],
        "activity": [{"action": a.action, "time": a.created_at} for a in activity],
    }


@router.get("/documents/{did}/versions")
def versions(did: UUID, owner: Owner, db: Database):
    doc = owned(db, owner.id, did)
    group = doc.file_metadata.get("version_group", str(did))
    rows = db.scalars(
        select(Document)
        .where(
            Document.owner_id == owner.id,
            or_(
                Document.id == UUID(group),
                Document.file_metadata["version_group"].astext == group,
            ),
        )
        .order_by(Document.created_at.desc())
    )
    return [
        {"id": d.id, "name": d.filename, "uploaded": d.created_at, "status": d.status}
        for d in rows
    ]


@router.get("/documents/{did}/information")
def information(did: UUID, owner: Owner, db: Database):
    doc = owned(db, owner.id, did)
    if doc.status != "ready":
        raise HTTPException(409)
    return {
        "language": doc.language,
        "findings": [
            {"page": p.page_number, "counts": inspect_page(p)[1]} for p in doc.pages
        ],
    }


@router.get("/documents/{did}/export")
def export(did: UUID, owner: Owner, db: Database, redact: bool = True):
    doc = owned(db, owner.id, did)
    if doc.status != "ready":
        raise HTTPException(409)
    result = {"pages": []}
    if not redact:
        result.update(
            filename=doc.filename,
            category=doc.category_override or doc.category,
            metadata={
                k: v for k, v in doc.file_metadata.items() if k != "version_group"
            },
        )
    for page in sorted(doc.pages, key=lambda p: p.page_number):
        item = {
            "page": page.page_number,
            "text": inspect_page(page)[0] if redact else page.content,
        }
        if not redact:
            item["entities"] = [
                {
                    "type": e.label,
                    "value": e.value,
                    "start": e.start_offset,
                    "end": e.end_offset,
                }
                for e in page.entities
            ]
        result["pages"].append(item)
    name = "redacted" if redact else "extracted"
    return JSONResponse(
        result,
        headers={
            "Content-Disposition": f'attachment; filename="{name}.json"',
            "Cache-Control": "no-store",
        },
    )


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    active: StrictBool


def operator(request, owner):
    if owner.id != request.app.state.settings.admin_id:
        raise HTTPException(403)


@router.get("/admin/users")
def users(
    request: Request,
    owner: Owner,
    db: Database,
    offset: int = Query(0, ge=0, le=100000),
):
    operator(request, owner)
    rows = db.scalars(
        select(User).order_by(User.created_at, User.id).offset(offset).limit(51)
    )
    return [
        {"id": u.id, "name": u.display_name, "email": u.email, "active": u.is_active}
        for u in rows
    ]


@router.patch("/admin/users/{uid}")
def change(uid: UUID, body: Change, request: Request, owner: Owner, db: Database):
    operator(request, owner)
    if uid == owner.id:
        raise HTTPException(409)
    user = db.get(User, uid, with_for_update=True)
    if not user:
        raise HTTPException(404)
    user.is_active = body.active
    if not body.active:
        revoke_all(db, user)
    record(
        db,
        owner.id,
        "Account enabled" if body.active else "Account suspended",
        uid,
        "user",
    )
    return {"active": user.is_active}
