"""Short-lived validation process. No database access, extraction or OCR."""

import sys
from pathlib import Path
from zipfile import ZipFile

from defusedxml.ElementTree import fromstring


def valid_docx(path):
    with ZipFile(path) as archive:
        entries = archive.infolist()
        names = set(archive.namelist())
        if (
            len(entries) > 1500
            or len(names) != len(entries)
            or sum(x.file_size for x in entries) > 50_000_000
        ):
            return False
        for item in entries:
            if (
                item.flag_bits & 1
                or item.filename.startswith("/")
                or ".." in item.filename.split("/")
                or "\\" in item.filename
                or item.filename.lower().endswith("vbaproject.bin")
            ):
                return False

        def part(name):
            if archive.getinfo(name).file_size > 4_000_000:
                raise ValueError("XML part too large")
            return fromstring(archive.read(name), forbid_dtd=True)

        types = part("[Content_Types].xml")
        if not any(
            node.get("PartName") == "/word/document.xml"
            and node.get("ContentType")
            == "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
            for node in types
        ):
            return False
        if not any(
            node.get("Type", "").endswith("/officeDocument")
            and node.get("Target", "").lstrip("/") == "word/document.xml"
            for node in part("_rels/.rels")
        ):
            return False
        doc = part("word/document.xml")
        return (
            doc.tag
            in (
                "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}document",
                "{http://purl.oclc.org/ooxml/wordprocessingml/main}document",
            )
            and doc.find("{*}body") is not None
            and archive.testzip() is None
        )


def validate(path, kind):
    with path.open("rb") as file:
        head = file.read(8)
    if kind == "docx":
        return head.startswith(b"PK\x03\x04") and valid_docx(path)
    if kind == "pdf":
        import pymupdf

        if not head.startswith(b"%PDF-"):
            return False
        with path.open("rb") as source:
            source.seek(max(0, path.stat().st_size - 1024))
            if not source.read().rstrip().endswith(b"%%EOF"):
                return False
        with pymupdf.open(path, filetype="pdf") as pdf:
            return (
                pdf.is_pdf
                and not pdf.needs_pass
                and not pdf.is_repaired
                and 0 < pdf.page_count <= 100
            )
    from PIL import Image

    expected = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG"}[kind]
    with Image.open(path, formats=[expected]) as image:
        if image.width * image.height > 16000000 or getattr(image, "n_frames", 1) != 1:
            return False
        image.verify()
    with Image.open(path, formats=[expected]) as image:
        image.load()
    return True


if __name__ == "__main__":
    sys.exit(0 if validate(Path(sys.argv[1]), sys.argv[2]) else 1)
