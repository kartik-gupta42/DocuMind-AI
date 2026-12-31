from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from sqlalchemy import delete, func, select
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from app.api.auth import Database, current_user
from app.models import Document, ProcessingJob, Report, User
from app.schemas.documents import DocumentInfo, DocumentList, Extraction, Filters
from app.services.audit import record
from app.storage.files import MIME, private_path, stage_delete, store

router = APIRouter(prefix="/documents", tags=["Documents"])
Owner = Annotated[User, Depends(current_user, scope="function")]


def owned(db, owner_id, document_id, *, lock=False):
    query = select(Document).where(
        Document.owner_id == owner_id, Document.id == document_id
    )
    doc = db.scalar(query.with_for_update() if lock else query)
    if not doc:
        raise HTTPException(404)
    return doc


@router.get("")
def listing(
    request: Request, owner: Owner, db: Database, filters: Annotated[Filters, Query()]
) -> DocumentList:
    conditions = [Document.owner_id == owner.id]
    if filters.file_type:
        conditions.append(Document.media_type == MIME[filters.file_type])
    if filters.status:
        conditions.append(Document.status == filters.status)
    if filters.search:
        conditions.append(Document.filename.icontains(filters.search, autoescape=True))
    totals = db.execute(
        select(
            Document.media_type,
            Document.status,
            func.count(),
            func.sum(Document.size_bytes),
        )
        .where(*conditions)
        .group_by(Document.media_type, Document.status)
    ).all()
    counts = {}
    for mime, status, count, size in totals:
        counts[mime] = counts.get(mime, 0) + count
    column = {
        "created_at": Document.created_at,
        "filename": func.lower(Document.filename),
        "size_bytes": Document.size_bytes,
    }[filters.sort]
    rows = db.scalars(
        select(Document)
        .where(*conditions)
        .order_by(
            column.asc() if filters.order == "asc" else column.desc(), Document.id
        )
        .offset((filters.page - 1) * filters.page_size)
        .limit(filters.page_size)
    )
    return DocumentList(
        items=rows.all(),
        total=sum(counts.values()),
        ready=sum(row[2] for row in totals if row[1] == "ready"),
        total_bytes=sum(row[3] for row in totals),
        formats=counts,
        page=filters.page,
        page_size=filters.page_size,
        max_upload_bytes=request.app.state.settings.max_upload_bytes,
    )


def save(db, owner, file, settings, version_of=None):
    group = {}
    if version_of:
        prior = owned(db, owner.id, version_of)
        group = {
            "version_group": prior.file_metadata.get("version_group", str(prior.id))
        }
    used = (
        db.scalar(
            select(func.sum(Document.size_bytes)).where(Document.owner_id == owner.id)
        )
        or 0
    )
    try:
        data = store(db, file, settings)
    except OSError as exc:
        raise HTTPException(503) from exc
    if used + data["size_bytes"] > settings.storage_quota_bytes:
        raise HTTPException(413, detail="Storage quota exceeded")
    doc = Document(
        owner_id=owner.id,
        file_metadata=group,
        filename=file.filename,
        status="pending",
        **data,
    )
    doc.jobs.append(ProcessingJob(kind="extract"))
    db.add(doc)
    db.flush()
    record(
        db, owner.id, "Revision uploaded" if version_of else "Document uploaded", doc.id
    )
    return DocumentInfo.model_validate(doc)


@router.post(
    "/upload",
    status_code=201,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["file"],
                        "properties": {"file": {"type": "string", "format": "binary"}},
                    }
                }
            },
        }
    },
)
async def upload(
    request: Request, owner: Owner, db: Database, version_of: UUID | None = None
) -> DocumentInfo:
    # Resolve the owner before parsing parts. Each request has exactly one file.
    async with request.form(max_files=1, max_fields=0) as form:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise HTTPException(422)
        return await run_in_threadpool(
            save, db, owner, file, request.app.state.settings, version_of
        )


@router.get("/{document_id}")
def details(document_id: UUID, owner: Owner, db: Database) -> DocumentInfo:
    return DocumentInfo.model_validate(owned(db, owner.id, document_id))


def extraction_job(db, doc):
    return db.scalar(
        select(ProcessingJob)
        .where(ProcessingJob.document_id == doc.id, ProcessingJob.kind == "extract")
        .order_by(ProcessingJob.created_at.desc())
        .limit(1)
    )


@router.get("/{document_id}/extraction")
def extraction(document_id: UUID, owner: Owner, db: Database) -> Extraction:
    doc = owned(db, owner.id, document_id)
    job = extraction_job(db, doc)
    return Extraction(
        status=doc.status,
        metadata=doc.file_metadata,
        pages=doc.pages if doc.status == "ready" else [],
        error_code=job.error_code if job else None,
        attempts=job.attempts if job else 0,
    )


@router.post("/{document_id}/retry", status_code=202)
def retry(document_id: UUID, owner: Owner, db: Database) -> DocumentInfo:
    doc = owned(db, owner.id, document_id, lock=True)
    job = extraction_job(db, doc)
    if doc.status != "failed" or not job or job.status != "failed":
        raise HTTPException(409)
    doc.status = job.status = "pending"
    job.started_at = job.finished_at = job.error_code = None
    db.flush()
    return DocumentInfo.model_validate(doc)


@router.get("/{document_id}/download", response_class=FileResponse)
def download(document_id: UUID, request: Request, owner: Owner, db: Database):
    doc = owned(db, owner.id, document_id)
    path = private_path(request.app.state.settings, doc.storage_key)
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(
        path,
        media_type=doc.media_type,
        filename=doc.filename,
        content_disposition_type="attachment",
    )


@router.delete("/{document_id}", status_code=204)
def remove(document_id: UUID, request: Request, owner: Owner, db: Database) -> Response:
    doc = owned(db, owner.id, document_id, lock=True)
    try:
        stage_delete(db, private_path(request.app.state.settings, doc.storage_key))
    except OSError as exc:
        raise HTTPException(503) from exc
    db.execute(
        delete(Report).where(
            Report.owner_id == owner.id, Report.document_ids.any(document_id)
        )
    )
    record(db, owner.id, "Document removed", document_id)
    db.delete(doc)
    db.flush()
    from app.services.graph_index import purge

    purge(db, owner.id)
    return Response(status_code=204)
