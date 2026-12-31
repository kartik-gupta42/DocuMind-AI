"""Exact character slices from one page, sized using the model tokenizer."""

import re
from bisect import bisect_right

BREAK = re.compile(r"[.!?।॥。！？][\"'’”)\]]*(?:\s+|$)|\n+")
TITLE = re.compile(
    r"^(?:#{1,6}\s+.+|(?:\d+\.)*\d+\.?\s+[A-Z].{1,90}|[A-Z][A-Z &-]{3,80})$"
)


def sections(text, headings):
    found = []
    for match in re.finditer(r"[^\r\n]+", text):
        line = match.group().strip()
        if line and (line in headings or TITLE.fullmatch(line)):
            found.append((match.start(), line[:240]))
    return found


def split_page(text, tokenizer, size, overlap, headings=(), previous=None):
    if size < 2 or not 0 <= overlap <= size // 2:
        raise ValueError("Invalid chunk policy")
    offsets = tokenizer(
        text,
        add_special_tokens=False,
        return_offsets_mapping=True,
        truncation=False,
        verbose=False,
    )["offset_mapping"]
    if not offsets:
        return [], previous
    starts = [a for a, _ in offsets]
    ends = [b for _, b in offsets]
    titles = sections(text, set(headings))
    breaks = {bisect_right(ends, m.end()) for m in BREAK.finditer(text)}
    boundaries = {bisect_right(ends, a) for a, _ in titles}
    result = []
    seen = set()
    start = 0
    last = 0
    while start < len(starts):
        limit = min(start + size, len(starts))
        cut = limit
        if limit < len(starts):
            floor = max(last + 1, start + size * 2 // 3)
            for choices in (boundaries, breaks):
                candidate = next(
                    (n for n in range(limit, floor - 1, -1) if n in choices), None
                )
                if candidate is not None:
                    cut = candidate
                    break
        # Some Unicode fragments share an offset. Keep them in one span.
        while cut < len(ends) and cut > start + 1 and starts[cut] < ends[cut - 1]:
            cut -= 1
        a = starts[start]
        b = ends[cut - 1]
        while a < b and text[a].isspace():
            a += 1
        while b > a and text[b - 1].isspace():
            b -= 1
        body = text[a:b]
        if body and body not in seen:
            seen.add(body)
            title_index = bisect_right(titles, (a, chr(0x10FFFF))) - 1
            heading = titles[title_index][1] if title_index >= 0 else previous
            result.append(
                {
                    "position": len(result),
                    "content": body,
                    "start_offset": a,
                    "end_offset": b,
                    "heading": heading,
                }
            )
        if cut == len(ends):
            break
        last = cut
        start = max(start + 1, cut - overlap)
        if cut in boundaries:
            start = cut
        while start < cut and start > 0 and starts[start] < ends[start - 1]:
            start += 1
    return result, titles[-1][1] if titles else previous
