"""Return offsets into unmodified page text, with rule spans taking priority."""

import re
from collections import Counter
from functools import lru_cache

TYPES = {
    "PERSON": "Person",
    "ORG": "Organization",
    "GPE": "Location",
    "LOC": "Location",
    "FAC": "Location",
    "DATE": "Date",
    "MONEY": "Money",
}
RULES = [
    ("Email", re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w.-]{1,190}\.[a-zA-Z]{2,24}\b")),
    (
        "Date",
        re.compile(
            r"\b(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})\b"
        ),
    ),
    (
        "Money",
        re.compile(
            r"(?:[$€£₹]|\b(?:USD|INR|EUR|GBP|Rs\.?))\s?\d[\d,]*(?:\.\d+)?|\b\d[\d,]*(?:\.\d+)?\s?(?:USD|INR|EUR|GBP|rupees|dollars)\b",
            re.IGNORECASE,
        ),
    ),
    ("Phone", re.compile(r"(?<![\w.,])\+?\(?\d(?:[\d ().-]{5,23})\d(?!\w)")),
]
NOISE = {
    "page",
    "pages",
    "figure",
    "table",
    "section",
    "chapter",
    "number",
    "date",
    "document",
    "example",
    "copyright",
    "form",
    "terms",
    "appendix",
    "contents",
    "information",
    "following",
    "use",
    "part",
    "new",
    "different",
    "result",
    "results",
    "available",
    "data",
}


@lru_cache(maxsize=1)
def language():
    import spacy

    return spacy.load(
        "en_core_web_sm", enable=["tok2vec", "tagger", "attribute_ruler", "ner"]
    )


def blocks(text):
    start = 0
    while start < len(text):
        end = min(len(text), start + 12000)
        if end < len(text):
            split = text.rfind(" ", start + 8000, end)
            if split > start:
                end = split + 1
        yield start, text[start:end]
        start = end


def analyze(pages):
    nlp = language()
    counts = Counter()
    first = {}
    entities = []
    for page_id, text in pages:
        seen = set()
        for base, block in blocks(text):
            doc = nlp(block)
            occupied = bytearray(len(block))

            def record(
                label,
                a,
                b,
                *,
                block=block,
                occupied=occupied,
                seen=seen,
                page_id=page_id,
                base=base,
            ):
                value = block[a:b]
                if not value.strip() or len(value) > 240 or any(occupied[a:b]):
                    return
                if label == "Phone" and not 10 <= sum(c.isdigit() for c in value) <= 15:
                    return
                occupied[a:b] = b"\x01" * (b - a)
                key = (label, " ".join(value.casefold().split()))
                if key in seen:
                    return
                seen.add(key)
                entities.append(
                    {
                        "page_id": page_id,
                        "value": value,
                        "label": label,
                        "start_offset": base + a,
                        "end_offset": base + b,
                    }
                )

            for label, pattern in RULES:
                for match in pattern.finditer(block):
                    record(label, *match.span())
            for span in doc.ents:
                if span.label_ in TYPES:
                    record(TYPES[span.label_], span.start_char, span.end_char)
            window = []
            for token in doc:
                if (
                    token.pos_ not in {"ADJ", "NOUN", "PROPN"}
                    or token.is_stop
                    or token.lower_ in NOISE
                    or len(token) < 2
                    or not token.is_alpha
                    or occupied[token.idx]
                ):
                    window = []
                    continue
                window = (window + [token])[-3:]
                if token.pos_ == "ADJ":
                    continue
                for start in range(len(window)):
                    a = window[start].idx
                    b = token.idx + len(token)
                    phrase = block[a:b]
                    if len(phrase) > 85 or "\n" in phrase:
                        continue
                    key = phrase.casefold()
                    counts[key] += 1
                    first.setdefault(
                        key,
                        {
                            "page_id": page_id,
                            "value": phrase,
                            "label": "Keyword",
                            "start_offset": base + a,
                            "end_offset": base + b,
                        },
                    )
    chosen = []
    for key in sorted(
        counts, key=lambda k: counts[k] * (1 + 0.45 * k.count(" ")), reverse=True
    ):
        if not any(
            " " + key + " " in " " + other + " " and counts[other] == counts[key]
            for other in chosen
        ):
            chosen.append(key)
        if len(chosen) == 15:
            break
    return entities + [first[k] for k in chosen]
