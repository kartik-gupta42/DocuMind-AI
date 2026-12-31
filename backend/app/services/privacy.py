"""Detect candidate PII in the extracted text only. Never rewrite original files."""

import re
from collections import Counter

from app.ml.entities import RULES


def inspect_page(page):
    spans = set()
    for kind, pattern in RULES:
        if kind in {"Phone", "Email"}:
            spans.update(
                (m.start(), m.end(), kind) for m in pattern.finditer(page.content)
            )
    for m in re.finditer(
        r"(?<!\d)(?:\d[ -]?){11,15}\d(?!\d)|\b[A-Z]{5}\d{4}[A-Z]\b", page.content
    ):
        spans.add((m.start(), m.end(), "Identifier"))
    names = {e.value for e in page.entities if e.label in {"Person", "Email", "Phone"}}
    if names:
        pattern = "|".join(
            re.escape(x) for x in sorted(names, key=len, reverse=True) if x
        )
        if pattern:
            for m in re.finditer(pattern, page.content, re.IGNORECASE):
                spans.add((m.start(), m.end(), "Personal detail"))
    pos = 0
    counts = Counter()
    out = []
    for a, b, kind in sorted(spans):
        if a >= pos:
            out.extend([page.content[pos:a], "[REDACTED]"])
            counts[kind] += 1
        pos = max(pos, b)
    return "".join(out) + page.content[pos:], dict(counts)
