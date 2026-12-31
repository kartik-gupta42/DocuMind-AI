"""Typed aliases, explicit affirmative relation templates and original codepoint offsets."""

import unicodedata

import regex as re

VOCAB = {
    "Technology": {
        "Artificial Intelligence": ["AI", "एआई", "कृत्रिम बुद्धिमत्ता", "कृत्रिम बुद्धि"],
        "Natural Language Processing": ["NLP", "एनएलपी", "प्राकृतिक भाषा प्रसंस्करण"],
        "Machine Learning": ["मशीन लर्निंग"],
        "Deep Learning": ["डीप लर्निंग"],
        "Optical Character Recognition": ["OCR", "ऑप्टिकल कैरेक्टर रिकग्निशन"],
        "Python": [],
        "PyTorch": [],
        "TensorFlow": [],
        "PostgreSQL": [],
        "React.js": ["ReactJS"],
    },
    "Algorithm": {
        "Random Forest": ["रैंडम फॉरेस्ट"],
        "Logistic Regression": ["लॉजिस्टिक रिग्रेशन"],
        "Support Vector Machine": ["SVM", "सपोर्ट वेक्टर मशीन"],
        "Linear Regression": [],
        "K-means": ["K means"],
        "Decision Tree": ["डिसीजन ट्री"],
        "Ant Colony Optimization": [],
        "BM25": [],
        "XGBoost": [],
        "Naive Bayes": [],
    },
    "Dataset": {"ImageNet": [], "MNIST": [], "CIFAR-10": [], "COCO dataset": []},
    "Product": {"Microsoft Excel": [], "Windows 11": [], "Google Drive": []},
    "Research topic": {
        "Computer Vision": ["कंप्यूटर विज़न"],
        "Sentiment Analysis": ["भावना विश्लेषण"],
        "Information Retrieval": ["सूचना पुनर्प्राप्ति"],
    },
    "Location": {
        "New Delhi": ["नई दिल्ली"],
        "Delhi": ["दिल्ली"],
        "Mumbai": ["मुंबई"],
        "India": ["भारत"],
    },
    "Organization": {
        "Indian Institute of Technology Delhi": ["IIT Delhi", "आईआईटी दिल्ली"]
    },
}


def normalize(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


ALIASES = {
    normalize(alias): (kind, name)
    for kind, entries in VOCAB.items()
    for name, other in entries.items()
    for alias in [name, *other]
}
BOUND = r"[\p{L}\p{M}\p{N}_]"
TERMS = re.compile(
    r"(?<!"
    + BOUND
    + r")(?:"
    + "|".join(re.escape(x) for x in sorted(ALIASES, key=len, reverse=True))
    + r")(?!"
    + BOUND
    + r")",
    re.I,
)
NAME = r"[A-Z][\w'-]*(?: [A-Z][\w'-]*){0,5}"
ORG = (
    NAME
    + r" (?:Labs|University|Institute|College|Ltd|Corporation|Inc|Foundation|Systems|Technologies)"
)
HINDI = r"[\p{Devanagari}]{2,30}(?: [\p{Devanagari}]{2,30}){0,3}"
SUBJECT = r"(?:[Tt]his (?:study|paper|research|project)|[Tt]he (?:study|paper|project|research)|[Ww]e)"
RULES = [
    (
        re.compile(rf"({NAME}) works (?:for|at) ({ORG})"),
        "Person",
        "WORKS_FOR",
        "Organization",
    ),
    (
        re.compile(rf"({ORG}) is (?:located|based) in ({NAME})"),
        "Organization",
        "LOCATED_IN",
        "Location",
    ),
    (
        re.compile(
            rf"({HINDI}) ((?:{HINDI}) (?:विश्वविद्यालय|संस्थान|लैब्स)) में काम करत[ाी] है"
        ),
        "Person",
        "WORKS_FOR",
        "Organization",
    ),
    (
        re.compile(rf"({HINDI} (?:विश्वविद्यालय|संस्थान|लैब्स)) ({HINDI}) में स्थित है"),
        "Organization",
        "LOCATED_IN",
        "Location",
    ),
]
SENTENCES = re.compile(r"[^.!?।;\n]+")
PROJECT = re.compile(
    rf"(?:(Project {NAME}|{NAME} Project) (uses|is related to) |{SUBJECT} (?:uses?|used|employs?|employed) )(?:the )?(.+)"
)
USE_HI = re.compile(
    r"(?:यह (?:अध्ययन|शोध|परियोजना)|इस (?:अध्ययन|शोध|परियोजना) में) (.+?) का उपयोग (?:करत[ाी] है|किया गया है)"
)
EXPLICIT = re.compile(
    r"(Event|Dataset|Algorithm|Product|Technology|Research topic|Organization|Person|Location|Project|संगठन|व्यक्ति|स्थान|डेटासेट|एल्गोरिदम|परियोजना)\s*:\s*(.{2,90})",
    re.I,
)
TYPES = {
    "संगठन": "Organization",
    "व्यक्ति": "Person",
    "स्थान": "Location",
    "डेटासेट": "Dataset",
    "एल्गोरिदम": "Algorithm",
    "परियोजना": "Project",
}


def terms(text):
    """Match normalized text, returning offsets in the unchanged source."""
    if unicodedata.is_normalized("NFC", text) and not re.search(r"[^\S ]|  ", text):
        for m in TERMS.finditer(text):
            yield m.span()
        return
    pieces = []
    ends = [0]
    for part in re.finditer(r"\s+|\X", text):
        value = " " if part[0].isspace() else unicodedata.normalize("NFC", part[0])
        pieces.append(value)
        ends.extend([part.end()] * len(value))
    for m in TERMS.finditer("".join(pieces)):
        yield ends[m.start()], ends[m.end()]


def detect(text, spans):
    mentions = {}
    relations = []

    def put(a, b, kind, name=None):
        raw = text[a:b]
        if not raw.strip() or len(raw) > 240:
            return None
        ref = (a, b)
        mentions[ref] = (kind, name or raw)
        return ref

    for a, b in terms(text):
        raw = text[a:b]
        if raw.casefold() in {"ai", "nlp", "ocr", "svm"}:
            if not raw.isupper():
                continue
            # Reject acronyms explicitly defined with another expansion.
            if (
                a
                and text[a - 1] == "("
                and not normalize(text[max(0, a - 100) : a - 1]).endswith(
                    normalize(ALIASES[normalize(raw)][1])
                )
            ):
                continue
        put(a, b, *ALIASES[normalize(raw)])
    for m in SENTENCES.finditer(text):
        line = m[0].strip()
        start = m.start() + len(m[0]) - len(m[0].lstrip())
        end = start + len(line)
        if (
            not line
            or len(line) > 450
            or text[end : end + 1] == "?"
            or re.match(
                r"(?i)(?:if|unless|whether|suppose|assuming|maybe|perhaps|why|when|how|does|is|not|only if)\b|\u0905\u0917\u0930 |\u092f\u0926\u093f ",
                line,
            )
        ):
            continue

        def span(match, n, start=start):
            a, b = match.span(n)
            return start + a, start + b

        if label := EXPLICIT.fullmatch(line):
            kind = TYPES.get(label[1], label[1].capitalize())
            a, b = span(label, 2)
            if (a, b) not in mentions:
                put(a, b, kind)
        for pattern, subject, verb, obj in RULES:
            if match := pattern.fullmatch(line):
                left = put(*span(match, 1), subject)
                a, b = span(match, 2)
                right = (
                    (a, b)
                    if mentions.get((a, b), (None,))[0] == obj
                    else put(a, b, obj)
                )
                if left and right:
                    relations.append((left, verb, right, start, end))
        use = PROJECT.fullmatch(line)
        hi = USE_HI.fullmatch(line)
        if use or hi:
            a, b = span(use, 3) if use else span(hi, 1)
            value = text[a:b]
            left = put(*span(use, 1), "Project") if use and use[1] else None
            verb = "RELATED_TO" if use and use[2] == "is related to" else "USES"
            # Only accept a recognized object followed by a narrow noun suffix.
            target = next(
                (
                    pos
                    for pos, (kind, _) in mentions.items()
                    if pos[0] == a
                    and pos[1] <= b
                    and kind
                    in {
                        "Algorithm",
                        "Dataset",
                        "Technology",
                        "Product",
                        "Research topic",
                    }
                    and text[pos[1] : b].lower()
                    in {
                        "",
                        " algorithm",
                        " dataset",
                        " model",
                        " classifier",
                        " method",
                    }
                ),
                None,
            )
            if not target and (
                named := re.fullmatch(rf"({NAME}) (dataset|algorithm)", value)
            ):
                target = put(a, a + len(named[1]), named[2].capitalize())
            if target and (verb == "USES" or left):
                relations.append((left, verb, target, start, end))
    occupied = bytearray(len(text))
    for a, b in mentions:
        occupied[a:b] = b"\1" * (b - a)
    for e in sorted(spans, key=lambda x: x.label == "Keyword"):
        a, b = e.start_offset, e.end_offset
        if text[a:b] != e.value or any(occupied[a:b]):
            continue
        if e.label in {"Email", "Phone"}:
            continue
        if e.label == "Keyword" and len(e.value) < 3:
            continue
        put(a, b, e.label)
        occupied[a:b] = b"\1" * (b - a)
    return mentions, relations
