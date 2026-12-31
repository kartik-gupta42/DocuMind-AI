from collections.abc import Callable

from app.schemas.text import TextStats
from app.services.text import measure

TextProcessor = Callable[[str], TextStats]


def get_text_processor() -> TextProcessor:
    return measure
