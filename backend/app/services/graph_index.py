"""Transactional rebuild from the same extracted text used by search and reports."""

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from app.ml.graph import detect, normalize
from app.models import Document
from app.models import GraphEntity as Entity
from app.models import GraphMention as Mention
from app.models import GraphRelationship as Edge


def purge(db, uid):
    db.execute(
        delete(Entity)
        .where(
            Entity.owner_id == uid,
            ~select(Mention.id)
            .where(Mention.entity_id == Entity.id, Mention.owner_id == uid)
            .exists(),
        )
        .execution_options(synchronize_session=False)
    )


def index_document(db, doc):
    uid = doc.owner_id
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext("graph:" + str(uid)))))
    pages = doc.pages
    ids = [p.id for p in pages]
    for table in [Edge, Mention]:
        db.execute(delete(table).where(table.owner_id == uid, table.page_id.in_(ids)))
    entities = {}
    occurrences = []
    links = []
    for page in pages:
        found, relations = detect(page.content, page.entities)
        refs = {}
        for pos, (kind, name) in found.items():
            key = (kind, normalize(name))
            entities.setdefault(key, name)
            refs[pos] = key
            a, b = pos
            occurrences.append((page.id, key, a, b, page.content[a:b]))
            links.append((page.id, None, "MENTIONS", key, a, b))
        for left, verb, right, a, b in relations:
            links.append(
                (page.id, refs[left] if left else None, verb, refs[right], a, b)
            )
    mapping = {}
    values = [
        {"owner_id": uid, "kind": kind, "normalized": norm, "name": name}
        for (kind, norm), name in entities.items()
    ]
    for start in range(0, len(values), 500):
        stmt = insert(Entity).values(values[start : start + 500])
        stmt = stmt.on_conflict_do_update(
            index_elements=["owner_id", "kind", "normalized"],
            set_={"name": Entity.name},
        )
        for key, kind, norm in db.execute(
            stmt.returning(Entity.id, Entity.kind, Entity.normalized)
        ):
            mapping[kind, norm] = key
    if occurrences:
        db.execute(
            insert(Mention),
            [
                {
                    "owner_id": uid,
                    "page_id": pid,
                    "entity_id": mapping[key],
                    "start_offset": a,
                    "end_offset": b,
                    "original": raw,
                }
                for pid, key, a, b, raw in occurrences
            ],
        )
        db.execute(
            insert(Edge),
            [
                {
                    "owner_id": uid,
                    "page_id": pid,
                    "subject_id": mapping.get(left),
                    "kind": verb,
                    "object_id": mapping[right],
                    "start_offset": a,
                    "end_offset": b,
                }
                for pid, left, verb, right, a, b in links
            ],
        )
    purge(db, uid)
    return len(occurrences), len(links)


def rebuild():
    from app.main import app

    with app.state.sessions() as db:
        ids = list(db.scalars(select(Document.id).where(Document.status == "ready")))
    counts = [0, 0]
    for did in ids:
        with app.state.sessions.begin() as db:
            doc = db.get(Document, did, with_for_update=True)
            if doc and doc.status == "ready":
                n, m = index_document(db, doc)
                counts[0] += n
                counts[1] += m
    print("Ready documents, mentions, evidence links:", len(ids), *counts)


if __name__ == "__main__":
    rebuild()
