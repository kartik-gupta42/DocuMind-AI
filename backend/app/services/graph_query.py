"""Owner-filtered graph traversal and exact source evidence."""

from collections import defaultdict

from sqlalchemy import func, or_, select
from sqlalchemy.orm import aliased

from app.ml.graph import ALIASES, normalize
from app.models import (
    Document,
    DocumentPage,
)
from app.models import GraphEntity as Entity
from app.models import GraphMention as Mention
from app.models import GraphRelationship as Edge


def nodes(db, uid, query="", kind=None, document=None, offset=0):
    q = (
        select(Entity)
        .join(Mention, Mention.entity_id == Entity.id)
        .join(DocumentPage, DocumentPage.id == Mention.page_id)
        .join(Document, Document.id == DocumentPage.document_id)
        .where(
            Entity.owner_id == uid,
            Mention.owner_id == uid,
            Document.owner_id == uid,
            Document.status == "ready",
        )
    )
    if document:
        q = q.where(Document.id == document)
    if kind:
        q = q.where(Entity.kind == kind)
    if query:
        term = normalize(query)
        name = normalize(ALIASES.get(term, ("", term))[1])
        q = q.where(
            or_(
                Entity.normalized.contains(name, autoescape=True),
                Entity.normalized.contains(term, autoescape=True),
            )
        )
    return db.scalars(
        q.group_by(Entity.id)
        .order_by(func.count().desc(), Entity.name, Entity.id)
        .offset(offset)
        .limit(61)
    ).all()


def edges(
    db, uid, ids=None, document=None, *, relations=None, target_kind=None, limit=300
):
    subject = aliased(Entity)
    target = aliased(Entity)
    source_span = func.substring(
        DocumentPage.content, Edge.start_offset + 1, Edge.end_offset - Edge.start_offset
    )
    q = (
        select(
            Edge,
            subject,
            target,
            Document.id,
            Document.filename,
            DocumentPage.page_number,
            source_span,
            Document.category,
            Document.category_override,
        )
        .join(DocumentPage, DocumentPage.id == Edge.page_id)
        .join(Document, Document.id == DocumentPage.document_id)
        .join(target, target.id == Edge.object_id)
        .outerjoin(subject, subject.id == Edge.subject_id)
        .where(
            Edge.owner_id == uid,
            Document.owner_id == uid,
            target.owner_id == uid,
            or_(Edge.subject_id.is_(None), subject.owner_id == uid),
            Document.status == "ready",
        )
    )
    if ids is not None:
        q = q.where(or_(Edge.object_id.in_(ids), Edge.subject_id.in_(ids)))
    if document:
        q = q.where(Document.id == document)
    if relations:
        q = q.where(Edge.kind.in_(relations))
    if target_kind:
        q = q.where(target.kind == target_kind)
    return db.execute(
        q.order_by(
            (Edge.kind == "MENTIONS").asc(),
            Document.filename,
            Document.id,
            DocumentPage.page_number,
            Edge.start_offset,
            Edge.kind,
            Edge.object_id,
            Edge.subject_id,
            Edge.id,
        ).limit(limit)
    ).all()


def entity_info(node):
    return {"id": node.id, "name": node.name, "kind": node.kind}


def view(rows, initial):
    entities = {n.id: entity_info(n) for n in initial}
    links = defaultdict(list)
    for edge, subject, target, did, name, page, quote, _, _ in rows:
        entities[target.id] = entity_info(target)
        if subject:
            entities[subject.id] = entity_info(subject)
        else:
            entities[did] = {"id": did, "kind": "Document", "name": name}
        links[(edge.subject_id or did, edge.kind, target.id)].append(
            {
                "document_id": did,
                "filename": name,
                "page_number": page,
                "quote": quote,
                "start_offset": edge.start_offset,
                "end_offset": edge.end_offset,
            }
        )
    return {
        "nodes": list(entities.values()),
        "edges": [
            {"source": a, "kind": k, "target": b, "evidence": v}
            for (a, k, b), v in links.items()
        ],
    }
