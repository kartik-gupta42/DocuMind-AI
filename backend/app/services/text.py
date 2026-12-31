import re

from app.schemas.text import TextStats


def measure(text: str) -> TextStats:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return TextStats(
        words=len(text.split()),
        characters=len(text),
        paragraphs=len(re.split(r"\n\s*\n", normalized.strip())),
    )
