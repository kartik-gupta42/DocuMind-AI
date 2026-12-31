from docx import Document
from docx.table import Table


def read_word(path):
    document = Document(path)
    props = document.core_properties
    meta = {
        k: str(getattr(props, k))[:500]
        for k in ("title", "author", "subject", "created", "modified", "keywords")
        if getattr(props, k)
    }
    blocks = []
    headings = []
    for block in document.iter_inner_content():
        if isinstance(block, Table):
            rows = ["\t".join(cell.text for cell in row.cells) for row in block.rows]
            blocks.append("\n".join(rows))
        else:
            if block.style and block.style.name.startswith("Heading"):
                headings.append(block.text[:240])
            blocks.append(block.text)
    meta.update(headings=headings[:100], tables=len(document.tables))
    return meta, [
        {
            "method": "docx",
            "content": "\n\n".join(blocks),
            "locator": "Word document body",
        }
    ]
