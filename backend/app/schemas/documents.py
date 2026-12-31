from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DocumentInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    filename: str
    media_type: str
    size_bytes: int
    created_at: datetime
    status: Literal["pending", "processing", "ready", "failed"]
    sha256: str


class PageText(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    page_number: int
    content: str
    method: str | None
    confidence: float | None
    locator: str | None


class Extraction(BaseModel):
    status: str
    metadata: dict
    pages: list[PageText]
    error_code: str | None
    attempts: int


class DocumentList(BaseModel):
    items: list[DocumentInfo]
    total: int
    page: int
    page_size: int
    max_upload_bytes: int
    total_bytes: int
    ready: int
    formats: dict[str, int]


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page: int = Field(1, ge=1, le=1000000)
    page_size: int = Field(20, ge=1, le=100)
    search: str = Field("", max_length=240)
    status: Literal["pending", "processing", "ready", "failed"] | None = None
    file_type: Literal["pdf", "docx", "jpg", "jpeg", "png"] | None = None
    sort: Literal["created_at", "filename", "size_bytes"] = "created_at"
    order: Literal["asc", "desc"] = "desc"

    @field_validator("search")
    @classmethod
    def safe_query(cls, value):
        if "\0" in value:
            raise ValueError("Invalid search.")
        return value.strip()
