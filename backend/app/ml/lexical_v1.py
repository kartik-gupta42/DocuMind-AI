"""Versioned tokenizer shared by ingestion, migration 0007 and queries."""

import unicodedata
from collections import Counter

import regex

WORD = regex.compile(r"[\p{L}\p{N}][\p{L}\p{N}\p{M}]*")
STOP = frozenset(
    [
        "the",
        "a",
        "an",
        "is",
        "are",
        "was",
        "were",
        "and",
        "or",
        "of",
        "on",
        "to",
        "at",
        "for",
        "in",
        "by",
        "it",
        "with",
        "from",
        "as",
        "be",
        "this",
        "that",
        "which",
        "what",
        "how",
        "do",
        "does",
        "can",
        "i",
        "my",
        "show",
        "me",
        "का",
        "की",
        "के",
        "को",
        "में",
        "पर",
        "से",
        "है",
        "हैं",
        "एक",
        "और",
        "या",
        "लिए",
        "क्या",
        "कैसे",
        "मुझे",
    ]
)


def words(text):
    return WORD.findall(unicodedata.normalize("NFC", text).casefold())


def phrase_text(content):
    segments = [
        " ".join(words(part)) for part in regex.split(r"[.!?।॥。！？]+", content)
    ]
    return " " + " | ".join(filter(None, segments)) + " "


def fields(content):
    tokens = words(content)
    return {
        "term_counts": dict(Counter(tokens)),
        "token_count": len(tokens),
        "lexemes": phrase_text(content),
    }
