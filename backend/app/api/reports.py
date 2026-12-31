import hashlib
import json
import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from starlette.concurrency import run_in_threadpool

from app.api.documents import Database, Owner
from app.models import Document, DocumentPage, Report
from app.schemas.reports import ReportRequest
from app.services.comparisons import comparison
from app.services.provider import configured
from app.services.report_pdf import export_pdf
from app.services.summaries import enhance, summarize

router = APIRouter(prefix="/reports", tags=["Document reports"])
log = logging.getLogger(__name__)


def sources(db, uid, ids):
    docs = {
        d.id: d
        for d in db.scalars(
            select(Document)
            .where(Document.owner_id == uid, Document.id.in_(ids))
            .options(
                selectinload(Document.pages).selectinload(DocumentPage.chunks),
                selectinload(Document.pages).selectinload(DocumentPage.entities),
            )
        )
    }
    if len(docs) != len(ids):
        raise HTTPException(404)
    ordered = [docs[i] for i in ids]
    if any(
        d.status != "ready" or not any(p.content.strip() for p in d.pages)
        for d in ordered
    ):
        raise HTTPException(409)
    return ordered


def fingerprint(docs, body, s):
    options = body.model_dump(mode="json", exclude={"retry"})
    version = [
        (
            str(d.id),
            d.filename,
            d.sha256,
            [
                (
                    str(p.updated_at),
                    sorted(str(c.id) for c in p.chunks),
                    sorted(str(e.id) for e in p.entities),
                )
                for p in d.pages
            ],
        )
        for d in docs
    ]
    model = (
        (
            s.llm_model,
            s.llm_base_url,
            s.llm_temperature,
            s.llm_max_tokens,
            s.llm_context_tokens,
            configured(s),
        )
        if body.enhance
        else None
    )
    return hashlib.sha256(
        json.dumps(
            ["v1", options, version, model, s.search_min_similarity], sort_keys=True
        ).encode()
    ).hexdigest()


def prepare(state, uid, body, key):
    with state.sessions() as db:
        docs = sources(db, uid, body.document_ids)
        if key != fingerprint(docs, body, state.settings):
            raise ValueError("Sources changed")
        groups = [summarize(db, d, body, state.settings) for d in docs]
    reports, corpora = zip(*groups, strict=True)
    result = {"mode": body.mode, "documents": list(reports), "degraded": False}
    if len(docs) > 1 and body.mode != "collection":
        result["comparison"] = comparison(reports, corpora, body.mode == "research")
    return result


def store(state, uid, rid, attempt, result):
    with state.sessions.begin() as db:
        row = db.scalar(
            select(Report)
            .where(Report.id == rid, Report.owner_id == uid, Report.attempt == attempt)
            .with_for_update()
        )
        if row:
            row.result = result
            row.status = "ready" if result else "failed"


async def build(state, uid, rid, attempt, body, key):
    try:
        data = await run_in_threadpool(prepare, state, uid, body, key)
        if body.enhance:
            for doc in data["documents"]:
                if not await enhance(doc, body, state.settings):
                    data["degraded"] = True
            if not data["degraded"]:
                data["model"] = state.settings.llm_model
    except Exception as exc:  # noqa: BLE001
        log.warning("Report processing failed (%s)", type(exc).__name__)
        data = None
    await run_in_threadpool(store, state, uid, rid, attempt, data)


def stale(row):
    return row.status == "running" and row.updated_at < datetime.now(UTC) - timedelta(
        minutes=35
    )


def info(row):
    return {
        "id": row.id,
        "created_at": row.created_at,
        "status": "failed" if stale(row) else row.status,
        "options": row.options,
    }


def find(db, uid, rid):
    row = db.scalar(select(Report).where(Report.owner_id == uid, Report.id == rid))
    if not row:
        raise HTTPException(404)
    return row


@router.post("", status_code=202)
async def generate(
    body: ReportRequest,
    owner: Owner,
    db: Database,
    request: Request,
    tasks: BackgroundTasks,
):
    state = request.app.state
    docs = await run_in_threadpool(sources, db, owner.id, body.document_ids)
    key = await run_in_threadpool(fingerprint, docs, body, state.settings)
    # current_session serializes writes per user. Commit before the background task runs.
    row = await run_in_threadpool(
        db.scalar,
        select(Report).where(Report.owner_id == owner.id, Report.fingerprint == key),
    )
    if row and not (
        body.retry
        and (stale(row) or row.status == "failed" or (row.result or {}).get("degraded"))
    ):
        return {**info(row), "reused": True}
    if state.chat_limits.admit("report-" + str(owner.id))[1]:
        raise HTTPException(429)
    if not row:
        row = Report(
            owner_id=owner.id,
            document_ids=body.document_ids,
            fingerprint=key,
            options=body.model_dump(mode="json", exclude={"retry"}),
        )
        db.add(row)
    row.status = "running"
    row.attempt = uuid4()
    row.result = None
    await run_in_threadpool(db.flush)
    await run_in_threadpool(db.refresh, row)
    tasks.add_task(build, state, owner.id, row.id, row.attempt, body, key)
    return {**info(row), "reused": False}


@router.get("")
def listing(owner: Owner, db: Database, offset: int = Query(0, ge=0)):
    rows = db.scalars(
        select(Report)
        .where(Report.owner_id == owner.id)
        .order_by(Report.created_at.desc(), Report.id)
        .offset(offset)
        .limit(51)
    ).all()
    return {"items": [info(r) for r in rows[:50]], "more": len(rows) > 50}


@router.get("/{rid}")
def detail(rid: UUID, owner: Owner, db: Database):
    row = find(db, owner.id, rid)
    return {**info(row), "result": row.result}


@router.get("/{rid}/pdf")
def pdf(rid: UUID, owner: Owner, db: Database):
    row = find(db, owner.id, rid)
    if not row.result:
        raise HTTPException(409)
    return Response(
        export_pdf(row.result),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="documind-{rid}.pdf"'},
    )


@router.delete("/{rid}", status_code=204)
def remove(rid: UUID, owner: Owner, db: Database):
    db.delete(find(db, owner.id, rid))
    return Response(status_code=204)
