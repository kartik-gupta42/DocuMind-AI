"""Escaped HTML via MuPDF Story for pagination and complex-script shaping."""

from html import escape
from io import BytesIO
from threading import Lock

import pymupdf

_pdf_lock = Lock()


def export_pdf(data):
    with _pdf_lock:
        return render(data)


def render(data):
    blocks = ["<p class='brand'>DOCUMIND AI &nbsp; / &nbsp; DOCUMENT INTELLIGENCE</p>"]

    def heading(title, level=2):
        blocks.append(f"<h{level}>{escape(title)}</h{level}>")

    def note(text):
        blocks.append("<p>" + escape(text) + "</p>")

    def evidence(items):
        for item in items:
            note(item["text"])
            label = escape(item["filename"]) + " · Page " + str(item["page_number"])
            blocks.append("<p class='ref'>" + label + "</p>")
            if item["text"] != item["quote"]:
                note("“" + item["quote"] + "”")

    heading(data["mode"].title() + " report", 1)
    for doc in data["documents"]:
        heading(doc["name"])
        note(f"{doc['covered']} of {doc['pages']} pages with usable evidence")
        for warning in doc["warnings"]:
            note(warning)
        if doc["synthesis"]:
            heading("AI synthesis", 3)
            evidence(doc["synthesis"])
        heading("Extractive takeaways", 3)
        evidence(doc["overview"])
        if data["mode"] in {"detailed", "sections", "pages"}:
            for part in doc["sections"]:
                heading(part["title"], 3)
                evidence(part["items"])
        for label, items in doc["features"].items():
            heading(label, 3)
            evidence(items)
    if comp := data.get("comparison"):
        for row in comp["matrix"]:
            heading(row["label"])
            for doc, cell in zip(data["documents"], row["cells"], strict=True):
                heading(doc["name"], 3)
                if cell:
                    evidence(cell)
                else:
                    note("No matching passage identified.")
        for label, key in [
            ("Shared wording and topics", "shared"),
            ("Potential discrepancies · verify context, dates and units", "conflicts"),
        ]:
            heading(label)
            for pair in comp[key]:
                evidence(pair)
            if not comp[key]:
                note("No clear match detected.")
        heading("Distinct wording")
        for diff in comp["differences"]:
            heading("Compared with " + diff["against"], 3)
            evidence(diff["items"])
    css = """body{font-family:sans-serif;font-size:10pt;color:#292421;line-height:1.4}
    h1{font-size:23pt}h2{color:#B84A2B;font-size:16pt}h3{font-size:12pt}
    .brand,.ref{color:#526B50;font-size:9pt}p{margin:5pt 0}"""
    story = pymupdf.Story(html="".join(blocks), user_css=css)
    out = BytesIO()
    page = pymupdf.paper_rect("a4")
    area = page + (45, 48, -45, -52)
    with pymupdf.DocumentWriter(out) as writer:
        more = True
        for _ in range(2000):
            if not more:
                break
            device = writer.begin_page(page)
            more, _ = story.place(area)
            story.draw(device)
            writer.end_page()
        if more:
            raise ValueError("PDF page limit exceeded")
    with pymupdf.open(stream=out.getvalue(), filetype="pdf") as pdf:
        for i, p in enumerate(pdf, 1):
            p.insert_text(
                (45, 814),
                f"DocuMind AI    /    {i} of {len(pdf)}",
                fontsize=9,
                color=(0.33, 0.35, 0.5),
            )
        return pdf.tobytes(garbage=4, deflate=True)
