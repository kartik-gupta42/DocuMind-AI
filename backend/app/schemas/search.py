from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.ml.lexical_v1 import words

Mode = Literal["semantic", "keyword", "hybrid"]


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=500)
    mode: Mode = "hybrid"
    document_id: UUID | None = None
    page_number: int | None = Field(None, ge=1, le=100, strict=True)
    file_type: Literal["pdf", "docx", "png", "jpg", "jpeg"] | None = None
    offset: int = Field(0, ge=0, le=199, strict=True)
    top_k: int | None = Field(None, ge=1, le=20, strict=True)
    min_similarity: float | None = Field(
        None, ge=-1, le=1, strict=True, allow_inf_nan=False
    )
    rerank: bool = Field(False, strict=True)

    @field_validator("query")
    @classmethod
    def valid_text(cls, value):
        tokens = words(value)
        if (
            not tokens
            or len(tokens) > 32
            or "\x00" in value
            or any(0xD800 <= ord(c) <= 0xDFFF for c in value)
        ):
            raise ValueError("Use one to 32 words.")
        return value.strip()


class Hit(BaseModel):
    document_id: UUID
    filename: str
    page_number: int
    chunk_id: UUID
    chunk_text: str
    position: int
    start_offset: int
    end_offset: int
    heading: str | None
    citation: str
    rank: int
    method: Mode
    cosine: float | None = None
    semantic_rank: int | None = None
    bm25: float | None = None
    keyword_rank: int | None = None
    phrase_match: bool = False
    rrf: float | None = None
    rerank_score: float | None = None


class Results(BaseModel):
    mode: Mode
    effective_mode: Mode
    reranked: bool
    warnings: list[str]
    pending: int
    terms: list[str]
    offset: int = 0
    has_more: bool = False
    results: list[Hit]
