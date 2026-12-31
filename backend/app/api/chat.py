"""Authenticated conversation CRUD and validated, cancellable answer streams."""

import json
import logging
import re
from datetime import UTC, datetime
from threading import BoundedSemaphore
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from sqlalchemy import delete, select
from starlette.concurrency import run_in_threadpool

from app.api.auth import current_session
from app.api.documents import Database, Owner, owned
from app.models import (
    Conversation,
    Document,
    DocumentChunk,
    DocumentPage,
    ExtractedEntity,
    Message,
)
from app.schemas.chat import Question, Title
from app.services import rag
from app.services.audit import record
from app.services.graph_answers import retrieve_graph
from app.services.provider import ChatCompletions, ProviderError, collect, configured

router = APIRouter(prefix="/conversations", tags=["Assistant"])
log = logging.getLogger(__name__)
slots = BoundedSemaphore(3)


def thread(db, uid, cid, lock=False):
    query = select(Conversation).where(
        Conversation.owner_id == uid, Conversation.id == cid
    )
    row = db.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise HTTPException(404)
    return row


def info(row):
    return {"id": row.id, "title": row.title, "updated_at": row.updated_at}


def item(row):
    return {
        "id": row.id,
        "role": row.role,
        "content": row.content,
        "created_at": row.created_at,
        **(row.details or {}),
    }


@router.get("")
def listing(owner: Owner, db: Database, request: Request, offset: int = Query(0, ge=0)):
    rows = db.scalars(
        select(Conversation)
        .where(Conversation.owner_id == owner.id)
        .order_by(Conversation.updated_at.desc(), Conversation.id)
        .offset(offset)
        .limit(51)
    ).all()
    s = request.app.state.settings
    return {
        "items": [info(x) for x in rows[:50]],
        "more": len(rows) > 50,
        "configured": configured(s),
        "local": s.llm_local,
        "model": s.llm_model,
    }


@router.get("/suggestions")
def suggestions(owner: Owner, db: Database, document_id: UUID | None = None):
    q = (
        select(ExtractedEntity.value)
        .join(DocumentPage, DocumentPage.id == ExtractedEntity.page_id)
        .join(Document, Document.id == DocumentPage.document_id)
        .where(
            Document.owner_id == owner.id,
            Document.status == "ready",
            ExtractedEntity.label.in_(
                ["KEYWORD", "Keyword", "keyword", "ORG", "PERSON"]
            ),
        )
    )
    if document_id:
        owned(db, owner.id, document_id)
        q = q.where(Document.id == document_id)
    topics = db.scalars(
        q.order_by(
            Document.updated_at.desc(),
            DocumentPage.page_number,
            ExtractedEntity.start_offset,
        ).limit(32)
    )
    return list(
        dict.fromkeys(
            f"What does the document say about {x}?"
            for x in topics
            if 2 < len(x) < 70 and not rag.INJECTION.search(x)
        )
    )[:3]


@router.post("", status_code=201)
def create(body: Title, owner: Owner, db: Database):
    row = Conversation(title=body.title, owner_id=owner.id)
    db.add(row)
    db.flush()
    return info(row)


@router.patch("/{cid}")
def rename(cid: UUID, body: Title, owner: Owner, db: Database):
    row = thread(db, owner.id, cid, True)
    row.title = body.title
    db.flush()
    db.refresh(row)
    return info(row)


@router.delete("/{cid}", status_code=204)
def remove(cid: UUID, owner: Owner, db: Database):
    db.delete(thread(db, owner.id, cid, True))
    return Response(status_code=204)


@router.delete("/{cid}/messages", status_code=204)
def clear(cid: UUID, owner: Owner, db: Database):
    row = thread(db, owner.id, cid, True)
    db.execute(delete(Message).where(Message.conversation_id == row.id))
    row.updated_at = datetime.now(UTC)
    return Response(status_code=204)


def verified_history(db, uid, messages):
    # A saved turn can outlive a document or an entire chunk revision.
    rows = [item(m) for m in messages]
    ids = {UUID(c["chunk_id"]) for row in rows for c in row.get("citations", [])}
    present = set()
    keys = list(ids)
    for start in range(0, len(keys), 500):
        present.update(
            (str(chunk), str(doc), page)
            for chunk, doc, page in db.execute(
                select(DocumentChunk.id, Document.id, DocumentPage.page_number)
                .select_from(DocumentChunk)
                .join(DocumentChunk.page)
                .join(DocumentPage.document)
                .where(
                    Document.owner_id == uid,
                    Document.status == "ready",
                    DocumentChunk.id.in_(keys[start : start + 500]),
                )
            )
        )
    for row in rows:
        if any(
            (c["chunk_id"], c["document_id"], c["page_number"]) not in present
            for c in row.get("citations", [])
        ):
            row.update(
                citations=[],
                insufficient=True,
                content="The source has been removed or reindexed. Ask again to check current evidence.",
            )
    return rows


@router.get("/{cid}/messages")
def history(cid: UUID, owner: Owner, db: Database):
    row = thread(db, owner.id, cid)
    return verified_history(db, owner.id, row.messages)


@router.get("/{cid}/messages/{mid}/citations")
def citations(cid: UUID, mid: UUID, owner: Owner, db: Database):
    thread(db, owner.id, cid)
    message = db.scalar(
        select(Message).where(
            Message.conversation_id == cid,
            Message.id == mid,
            Message.role == "assistant",
        )
    )
    if message is None:
        raise HTTPException(404)
    return verified_history(db, owner.id, [message])[0].get("citations", [])


def prepare(db, owner, cid, body):
    row = thread(db, owner, cid)
    for did in body.document_ids:
        owned(db, owner, did)
    prior = row.messages
    if body.regenerate:
        if (
            len(prior) < 2
            or prior[-1].id != body.regenerate
            or prior[-1].role != "assistant"
            or prior[-2].content != body.question
            or prior[-2].details != options(body)
        ):
            raise HTTPException(409)
        prior = prior[:-2]
    if len(prior) >= 100:
        raise HTTPException(409)
    same = [
        m.content
        for m in prior[-4:]
        if m.role == "user"
        and (m.details or {}).get("document_ids") == options(body)["document_ids"]
    ]
    return row.updated_at, same


def options(body):
    return body.model_dump(mode="json", exclude={"question", "regenerate"})


def evidence(state, uid, body, previous):
    with state.sessions() as db:
        graph = retrieve_graph(db, uid, body)
    if graph is not None:
        claims, sources, warnings = graph
        if not sources or not any(
            word in body.question.casefold()
            for word in (
                "explain",
                "describe",
                "why ",
                "how ",
                "\u0938\u092e\u091d\u093e",
                "\u0935\u093f\u0935\u0930\u0923",
            )
        ):
            return [], sources, warnings, claims
        if sources:
            messages, sources = rag.prompt(body, previous, sources, state.settings)
            return messages, sources, warnings, []
    return (*context(state, uid, body, previous), [])


def context(state, uid, body, previous):
    with state.sessions() as db:
        hits, warnings = rag.retrieve(db, uid, body, previous, state.settings)
    messages, sources = rag.prompt(body, previous, hits, state.settings)
    return messages, sources, warnings


def persist(request, uid, cid, version, body, content, claims, warnings, sources):
    with request.app.state.sessions.begin() as db:
        user, _ = current_session(request, db)
        if user.id != uid:
            raise HTTPException(401)
        row = thread(db, uid, cid, True)
        if row.updated_at != version:
            raise HTTPException(409)
        keys = {h.chunk_id for h in sources}
        if keys:
            present = set(
                db.scalars(
                    select(DocumentChunk.id)
                    .join(DocumentChunk.page)
                    .join(DocumentPage.document)
                    .where(Document.owner_id == uid, DocumentChunk.id.in_(keys))
                )
            )
            if present != keys:
                raise HTTPException(409)
        if body.regenerate:
            db.delete(row.messages[-1])
            db.flush()
            pos = len(row.messages) - 1
            question = row.messages[-2]
        else:
            pos = len(row.messages) + 1
            question = Message(
                conversation_id=cid,
                position=pos - 1,
                role="user",
                content=body.question,
                details=options(body),
            )
            db.add(question)
        answer = Message(
            conversation_id=cid,
            position=pos,
            role="assistant",
            content=content,
            details={
                "citations": claims,
                "warnings": warnings,
                "insufficient": not claims,
                "model": "Knowledge graph"
                if claims and "relationship" in claims[0]
                else request.app.state.settings.llm_model,
            },
        )
        db.add(answer)
        record(db, uid, "Assistant response", cid, "conversation")
        row.updated_at = datetime.now(UTC)
        db.flush()
        return [item(question), item(answer)]


def event(kind, data):
    return (
        json.dumps({"event": kind, "data": jsonable_encoder(data)}, ensure_ascii=False)
        + "\n"
    )


async def events(request, uid, cid, body, version, previous):
    state = request.app.state
    s = state.settings
    if not slots.acquire(blocking=False):
        yield event("error", "rate_limited")
        return
    try:
        yield event("status", "Searching and reranking passages…")
        messages, sources, warnings, claims = await run_in_threadpool(
            evidence, state, uid, body, previous
        )
        if claims:
            for claim in claims:
                yield event("claim", claim)
        elif sources:
            if await request.is_disconnected():
                return
            yield event("status", "Checking the answer against the sources…")
            batches = [(messages, sources)]
            if body.task == "compare":
                batches = []
                for did in body.document_ids:
                    subset = [h for h in sources if h.document_id == did]
                    scoped = body.model_copy(
                        update={"task": "ask", "document_ids": [did]}
                    )
                    prompt, subset = rag.prompt(scoped, previous, subset, s)
                    prompt[0]["content"] += (
                        " You are reporting one side of a comparison. Report only this document's relevant facts even if the question asks to compare."
                    )
                    batches.append((prompt, subset))
            for prompt, subset in batches:
                async for raw in collect(ChatCompletions(s), prompt, s.llm_timeout):
                    claim = rag.bind(raw, subset)
                    if rag.language(body) == "Hindi" and not re.search(
                        r"[\u0900-\u097f]", claim["text"]
                    ):
                        warnings.append(
                            "The provider returned an untranslated statement. Check the original quotation."
                        )
                    claim["id"] = sources.index(subset[claim["id"] - 1]) + 1
                    if claim not in claims:
                        claims.append(claim)
                        if body.task != "compare":
                            yield event("claim", claim)
        if await request.is_disconnected():
            return
        content, claims = rag.finish(body, claims)
        saved = await run_in_threadpool(
            persist,
            request,
            uid,
            cid,
            version,
            body,
            content,
            claims,
            warnings,
            sources,
        )
        yield event("done", saved)
    except ProviderError as exc:
        yield event("error", str(exc))
    except TimeoutError:
        yield event("error", "timeout")
    except ValidationError:
        yield event("error", "format")
    except HTTPException as exc:
        yield event("error", str(exc.status_code))
    except Exception as exc:  # noqa: BLE001
        log.warning("Assistant failure: %s", type(exc).__name__)
        yield event("error", "unavailable")
    finally:
        slots.release()


@router.post("/{cid}/messages")
async def send(cid: UUID, body: Question, owner: Owner, db: Database, request: Request):
    state = request.app.state
    version, previous = await run_in_threadpool(prepare, db, owner.id, cid, body)
    if not configured(state.settings):
        return Response(
            event("error", "configuration"),
            status_code=503,
            media_type="application/json",
        )
    if state.chat_limits.admit(str(owner.id))[1]:
        raise HTTPException(429)
    return StreamingResponse(
        events(request, owner.id, cid, body, version, previous),
        media_type="application/x-ndjson",
        headers={"X-Accel-Buffering": "no"},
    )
