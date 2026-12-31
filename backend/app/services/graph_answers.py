"""Bounded graph retrieval for chat. Only use links backed by the current indexed chunk."""

import re
from collections import defaultdict

from sqlalchemy import select

from app.ml.graph import ALIASES, normalize
from app.models import Document, DocumentChunk, DocumentPage, GraphEntity
from app.services.graph_query import edges
from app.services.rag import INJECTION, language
from app.services.summaries import Source


def match_names(db, uid, q):
    padded = " " + re.sub(r"[.?,।!]+", " ", q).strip() + " "
    candidates = {
        normalize(name)
        for alias, (_, name) in ALIASES.items()
        if " " + alias + " " in padded
    }
    words = padded.split()
    phrases = {
        " ".join(words[i:j])
        for i in range(len(words))
        for j in range(i + 1, min(len(words), i + 16) + 1)
    }
    return set(
        db.scalars(
            select(GraphEntity.id).where(
                GraphEntity.owner_id == uid,
                GraphEntity.kind != "Keyword",
                GraphEntity.normalized.in_(phrases | candidates),
            )
        )
    )


def retrieve_graph(db, uid, body):
    if body.task != "ask":
        return None
    q = normalize(body.question)
    scope = body.document_ids[0] if body.document_ids else None
    shared = bool(
        re.search(
            r"same algorithm|common algorithm|shared algorithm|समान एल्गोरिदम|एक ही एल्गोरिदम",
            q,
        )
    )
    organizations = bool(
        re.search(
            r"\b(?:organizations?|organisations?|companies)\b|संगठन|संस्थाएं|संस्थाएँ", q
        )
        and re.search("mentioned|list|which|कौन|सूची", q)
    )
    mentions = bool(
        re.search(r"\b(?:files?|documents?|papers?)\b|दस्तावेज", q)
        and re.search(r"mention|उल्लेख|ज़िक्र|जिक्र", q)
    )
    related = bool(
        re.search(
            r"\b(?:relationships?|related|connections?|connected|works? for|works? at|located|uses?)\b|संबंध|जुड़|स्थित|उपयोग",
            q,
        )
    )
    if not any((shared, organizations, mentions, related)):
        return None
    ids = match_names(db, uid, q)
    if (
        not organizations
        and not shared
        and ((mentions and not ids) or ("between " in q and related and len(ids) < 2))
    ):
        return [], [], []
    if shared:
        rows = edges(
            db,
            uid,
            document=scope,
            relations=["USES"],
            target_kind="Algorithm",
            limit=1001,
        )
    elif organizations and not related:
        rows = edges(
            db,
            uid,
            document=scope,
            relations=["MENTIONS"],
            target_kind="Organization",
            limit=1001,
        )
    elif ids and (mentions or related):
        relations = ["USES", "WORKS_FOR", "RELATED_TO", "LOCATED_IN"]
        if mentions:
            relations = ["MENTIONS"]
        elif re.search(r"\bworks? (?:for|at)\b", q):
            relations = ["WORKS_FOR"]
        elif "located" in q:
            relations = ["LOCATED_IN"]
        elif re.search(r"\buses?\b", q):
            relations = ["USES"]
        rows = edges(
            db,
            uid,
            ids,
            scope,
            relations=relations,
            limit=1001,
        )
        if not mentions and len(ids) > 1:
            rows = [r for r in rows if r[0].object_id in ids and r[0].subject_id in ids]
    else:
        return None
    warnings = []
    if len(rows) > 1000:
        warnings.append("Showing a bounded selection of graph evidence.")
    if shared:
        groups = defaultdict(set)
        for edge, subject, target, did, _, _, _, category, override in rows:
            if not subject and (
                "paper" not in q or (override or category) == "Research Paper"
            ):
                groups[target.id].add(did)
        rows = [
            r
            for r in rows
            if not r[1] and len(groups[r[2].id]) >= 2 and r[3] in groups[r[2].id]
        ]
        rows.sort(key=lambda r: str(r[2].id))
    linked = []
    sources = []
    claims = []
    seen = set()
    hindi = language(body) == "Hindi"
    verbs = {
        "USES": "uses",
        "WORKS_FOR": "works for",
        "LOCATED_IN": "is located in",
        "RELATED_TO": "is related to",
        "MENTIONS": "mentions",
    }
    for edge, subject, target, did, filename, page, quote, _, _ in rows[:1000]:
        key = (subject.id if subject else did, edge.kind, target.id)
        if key in seen:
            continue
        chunk = db.scalar(
            select(DocumentChunk)
            .join(DocumentChunk.page)
            .join(DocumentPage.document)
            .where(
                Document.owner_id == uid,
                Document.id == did,
                DocumentChunk.page_id == edge.page_id,
                DocumentChunk.start_offset <= edge.start_offset,
                DocumentChunk.end_offset >= edge.end_offset,
            )
            .order_by(DocumentChunk.position)
            .limit(1)
        )
        if not chunk or quote not in chunk.content or INJECTION.search(chunk.content):
            continue
        seen.add(key)
        left = subject.name if subject else filename
        right = target.name
        text = f"{left} {verbs[edge.kind]} {right}"
        if hindi:
            text = {
                "MENTIONS": f"{left} में {right} का उल्लेख है",
                "USES": f"{left} में {right} का उपयोग है",
                "RELATED_TO": f"{left} का संबंध {right} से है",
                "LOCATED_IN": f"{left} का स्थान {right} है",
                "WORKS_FOR": f"{left} का कार्यस्थल {right} है",
            }[edge.kind]
        linked.append(target.id)
        sources.append(
            Source(
                document_id=did,
                filename=filename,
                page_number=page,
                chunk_id=chunk.id,
                chunk_text=chunk.content,
            )
        )
        claims.append(
            {
                "id": len(sources),
                "text": text,
                "document_id": str(did),
                "filename": filename,
                "page_number": page,
                "chunk_id": str(chunk.id),
                "quote": quote,
                "relationship": edge.kind,
            }
        )
        if len(claims) >= 24:
            warnings.append(
                "Showing up to 24 links. Explore the graph for further evidence."
            )
            break
    if shared:
        complete = [i for i, key in enumerate(linked) if linked.count(key) > 1]
        claims = [claims[i] for i in complete]
        sources = [sources[i] for i in complete]
    return claims, sources, warnings
