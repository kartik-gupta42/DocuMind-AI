from fastapi import APIRouter, Request

from app.api.documents import Database, Owner
from app.schemas.search import Results, SearchRequest
from app.services.audit import record
from app.services.search import search

router = APIRouter(tags=["Search"])


@router.post("/search")
def search_documents(
    body: SearchRequest, request: Request, db: Database, owner: Owner
) -> Results:
    result = search(db, owner.id, body, request.app.state.settings)
    record(db, owner.id, "Search", body.document_id, "search")
    return result
