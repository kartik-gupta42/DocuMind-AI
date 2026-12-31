from fastapi import APIRouter

from app.api import (
    auth,
    chat,
    documents,
    embeddings,
    graph,
    health,
    reports,
    search,
    text,
    understanding,
    workspace,
)
from app.schemas.common import ERROR_RESPONSES

router = APIRouter(responses=ERROR_RESPONSES)
router.include_router(workspace.router)
router.include_router(graph.router)
router.include_router(health.router)
router.include_router(text.router)
router.include_router(auth.router)
router.include_router(documents.router)

router.include_router(understanding.router)

router.include_router(embeddings.router)

router.include_router(search.router)

router.include_router(chat.router)
router.include_router(reports.router)
