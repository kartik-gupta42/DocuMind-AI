from pydantic import BaseModel, ConfigDict, Field, field_validator


class TextInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=1, max_length=20000)

    @field_validator("text")
    @classmethod
    def require_content(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("Enter some text.")
        value.encode("utf-8")  # Reject unpaired surrogate code points.
        return value


class TextStats(BaseModel):
    words: int
    characters: int
    paragraphs: int
