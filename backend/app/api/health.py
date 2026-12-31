from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.schemas.common import Health

router = APIRouter(tags=["System"])


@router.get("/health")
async def health() -> Health:
    """Process liveness only. No external dependency checks."""
    return Health()


@router.get("/health/database")
def database_health(
    session: Annotated[Session, Depends(get_session, scope="function")],
) -> Health:
    """Check migration state, access to the embedding table and pgvector execution."""
    ready = session.scalar(
        text("""
        SELECT current_schema() = 'documind'
            AND (SELECT version_num FROM alembic_version) = '0010'
            AND has_table_privilege('auth_sessions','SELECT')
            AND has_table_privilege('graph_entities','SELECT')
            AND has_table_privilege('graph_mentions','SELECT')
            AND has_table_privilege('graph_relationships','SELECT')
            AND has_table_privilege('embeddings', 'SELECT')
            AND format_type((SELECT atttypid FROM pg_attribute WHERE attrelid='embeddings'::regclass AND attname='embedding'), (SELECT atttypmod FROM pg_attribute WHERE attrelid='embeddings'::regclass AND attname='embedding')) = 'vector(384)'
            AND vector_dims('[1,2]'::vector) = 2
    """)
    )
    if not ready:
        raise HTTPException(status_code=503)
    return Health()
