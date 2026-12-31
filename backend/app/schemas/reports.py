from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.ml.lexical_v1 import words
from app.schemas.chat import Strict


class ReportRequest(Strict):
    document_ids: list[UUID] = Field(min_length=1, max_length=6)
    mode: Literal[
        "collection",
        "short",
        "detailed",
        "executive",
        "sections",
        "pages",
        "points",
        "comparison",
        "research",
    ]
    focus: str = Field(default="", max_length=300)
    enhance: bool = Field(False, strict=True)
    retry: bool = Field(False, strict=True)

    @model_validator(mode="after")
    def check(self):
        n = len(self.document_ids)
        if n != len(set(self.document_ids)) or (
            (self.mode in ("comparison", "research", "collection")) != (n > 1)
        ):
            raise ValueError(
                "Choose one document for a summary or two to six for collection or comparison."
            )
        if self.focus and (
            not 1 <= len(words(self.focus)) <= 32 or "\x00" in self.focus
        ):
            raise ValueError("Invalid focus")
        return self
