from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Document, DocumentChunk, DocumentPage, Embedding


def nearest(
    session: Session,
    *,
    owner_id: UUID,
    model_name: str,
    revision: str,
    vector: list[float],
    limit: int = 10,
    page_number: int | None = None,
    document_id: UUID | None = None,
    media_type: str | None = None,
    approximate: bool = False,
    phrase: str | None = None,
    ready_only: bool = False,
):
    if not 1 <= limit <= 100 or not any(vector):
        raise ValueError("Expected a nonzero query vector and a limit from 1 to 100.")
    distance = Embedding.embedding.cosine_distance(vector)
    query = (
        select(
            Document.id,
            DocumentPage.page_number,
            DocumentChunk.id.label("chunk_id"),
            distance.label("distance"),
        )
        .select_from(Embedding)
        .join(Embedding.chunk)
        .join(DocumentChunk.page)
        .join(DocumentPage.document)
        .where(
            Document.owner_id == owner_id,
            Embedding.model_name == model_name,
            Embedding.revision == revision,
        )
        .order_by(distance)
        .limit(limit)
    )
    if media_type is not None:
        query = query.where(Document.media_type == media_type)
    if ready_only:
        query = query.where(Document.status == "ready")
    if phrase:
        query = query.where(func.strpos(DocumentChunk.lexemes, phrase) > 0)
    if page_number is not None:
        query = query.where(DocumentPage.page_number == page_number)
    if document_id is not None:
        query = query.where(Document.id == document_id)
    # Exact ranking avoids HNSW post-filter shortfalls in a narrow owner scope.
    if not approximate:
        query = query.order_by(None).order_by(distance + 0, DocumentChunk.id)
    return session.execute(query).all()
