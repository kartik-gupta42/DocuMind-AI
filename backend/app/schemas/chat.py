from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.ml.lexical_v1 import words


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Title(Strict):
    title: str = Field(min_length=1, max_length=150, pattern=r"^[^\x00-\x1f]+$")


class Question(Strict):
    question: str = Field(min_length=1, max_length=500)
    document_ids: list[UUID] = Field(default_factory=list, max_length=2)
    task: Literal["ask", "summarize", "compare"] = "ask"
    language: Literal["auto", "English", "Hindi"] = "auto"
    style: Literal["concise", "detailed"] = "concise"
    regenerate: UUID | None = None

    @model_validator(mode="after")
    def valid(self):
        n = len(self.document_ids)
        if (
            not 1 <= len(words(self.question)) <= 32
            or "\x00" in self.question
            or n != len(set(self.document_ids))
            or (self.task == "ask" and n > 1)
            or (self.task == "compare" and n != 2)
            or (self.task == "summarize" and n != 1)
        ):
            raise ValueError("Check question and document selection.")
        return self


class Claim(Strict):
    text: str = Field(min_length=1, max_length=1200)
    source: int = Field(strict=True, ge=1, le=12)
    quote: str = Field(min_length=3, max_length=900)


class Answer(Strict):
    claims: list[Claim] = Field(max_length=12)
