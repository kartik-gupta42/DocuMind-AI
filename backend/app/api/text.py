from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import TextProcessor, get_text_processor
from app.schemas.text import TextInput, TextStats

router = APIRouter(prefix="/text", tags=["Text"])


@router.post("/stats")
def text_stats(
    payload: TextInput,
    measure: Annotated[TextProcessor, Depends(get_text_processor)],
) -> TextStats:
    """Count whitespace-separated words, Unicode code points and paragraphs."""
    return measure(payload.text)
