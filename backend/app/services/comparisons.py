"""Cross-document evidence alignment. Missing matches are not evidence of absence."""

import re
from collections import defaultdict
from itertools import combinations

from app.services.summaries import DATES, MONEY, NUMBER, choose, public

RESEARCH = {
    "Research problem": r"problem|challenge|motivat|research question|समस्या",
    "Objectives": r"objective|purpose|aim|our goal|उद्देश्य",
    "Methodology": r"method|approach|experiment|procedure|विधि",
    "Algorithms": r"algorithm|classifier|regression|transformer|neural network|random forest|svm|cnn|lstm|एल्गोरिदम",
    "Datasets": r"data\s?set|corpus|training data|samples|benchmark|records|डेटासेट",
    "Results": r"result|accuracy|precision|recall|f1|achiev|performance|outperform|परिणाम",
    "Limitations": r"limitation|weakness|limited to|does not address|cannot|सीमा",
    "Future work": r"future (work|research|direction)|further (work|research)|next steps|भविष्य",
    "Possible research gaps · interpretation": r"research gap|remains (unknown|open|unexplored)|not yet studied|unresolved|underexplored",
}
TECH = re.compile(
    r"\b(specifications?|capacity|version|resolution|latency|bandwidth|dimensions?)\b|\d\s*(?:gb|mb|kg|mhz|ghz|km|mm|ms|kw|mpa|volts?|watts?)\b",
    re.IGNORECASE,
)
MEASURE = re.compile(
    r"(?<![\w.])(?:[$₹€£]\s*)?\d+(?:[.,]\d+)*(?:\s*(?:%|usd|inr|dollars?|rupees?|gb|mb|kg|mhz|ghz|km|mm|ms|kw|watts?)(?!\w))?",
    re.IGNORECASE,
)


def contrast_key(row):
    """Only align explicit opposite predicates on otherwise identical statements."""
    text = row["text"].casefold()
    match = re.search(r"\b(is|are|was|were|can|will|has|have) (not )?(\w+)", text)
    if not match or len(row["terms"]) < 2:
        return None
    return (
        text[: match.start()] + match[1] + " " + text[match.start(3) :],
        bool(match[2]),
    )


def comparison(reports, corpora, research):
    matrix = []

    def row(label, select):
        cells = [
            list(map(public, choose([x for x in items if select(x)], 3)))
            for items in corpora
        ]
        matrix.append({"label": label, "cells": cells})

    matrix.append(
        {"label": "Main topics", "cells": [d["overview"][:3] for d in reports]}
    )
    row(
        "Key findings",
        lambda x: re.search(
            "result|finding|found|conclu|demonstrat|achiev|परिणाम",
            x["text"],
            re.IGNORECASE,
        ),
    )
    row("Dates", lambda x: "Date" in x["labels"] or DATES.search(x["text"]))
    row("People and organizations", lambda x: x["labels"] & {"Person", "Organization"})
    row("Monetary values", lambda x: "Money" in x["labels"] or MONEY.search(x["text"]))
    row("Technical specifications", lambda x: TECH.search(x["text"]))
    if research:
        for label, pattern in RESEARCH.items():
            row(
                label,
                lambda x, pattern=pattern: re.search(
                    pattern, x["heading"] + " " + x["text"], re.IGNORECASE
                ),
            )
    shared = []
    differences = []
    conflicts = []
    for a, b in combinations(corpora, 2):
        right = {r["text"].casefold(): r for r in b}
        same = [r for r in a if r["text"].casefold() in right]
        for x in choose(same, 3):
            shared.append([public(x), public(right[x["text"].casefold()])])

        # Compare a single quantity only when its full surrounding statement,
        # heading, in-sentence dates and unit all match. Always request review.
        def signature(x):
            text = x["text"].casefold()
            matches = list(MEASURE.finditer(text))
            if not matches:
                return None
            m = matches[-1]
            if DATES.fullmatch(m[0]) or len(x["terms"]) < 3:
                return None
            unit = re.sub(r"[\d.,\s]", "", m[0])
            if not unit:
                return None
            heading = x["heading"].casefold()
            return (
                "" if heading.startswith("page ") else heading,
                text[: m.start()] + unit + text[m.end() :],
            )

        lookup = defaultdict(list)
        for r in b:
            if key := signature(r):
                lookup[key].append(r)
        for r in a:
            if key := signature(r):
                for other in lookup.get(key, [])[:1]:
                    if (
                        r["text"].casefold() != other["text"].casefold()
                        and len(conflicts) < 40
                    ):
                        conflicts.append([public(r), public(other)])
        predicates = {contrast_key(x): x for x in b}
        for x in a:
            if pair := contrast_key(x):
                y = predicates.get((pair[0], not pair[1]))
                if y and len(conflicts) < 40 and x["heading"] == y["heading"]:
                    conflicts.append([public(x), public(y)])
        for source, target in [(a, b), (b, a)]:
            vocab = set().union(*(r["terms"] for r in target))
            unique = [r for r in source if r["terms"] - vocab]
            if unique:
                differences.append(
                    {
                        "against": target[0]["filename"],
                        "items": list(map(public, choose(unique, 3))),
                    }
                )
        if not same:
            lookup = {}
            for x in b:
                for term in x["terms"]:
                    if len(term) > 3 and not NUMBER.search(term):
                        lookup.setdefault(term, x)
            for x in choose(a, 8):
                common = [lookup[t] for t in sorted(x["terms"]) if t in lookup]
                if common:
                    shared.append([public(x), public(common[0])])
                    break
    return {
        "matrix": matrix,
        "shared": shared,
        "differences": differences,
        "conflicts": conflicts,
    }
