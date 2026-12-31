"""Short-lived parser entrypoint. Results leave through the private output file."""

import json
import sys
from pathlib import Path


def extract(path):
    from app.extraction.ocr import recognize

    if path.suffix == ".pdf":
        from app.extraction.pdf import read_pdf

        metadata, pages = read_pdf(path, recognize)
    elif path.suffix == ".docx":
        from app.extraction.word import read_word

        metadata, pages = read_word(path)
    elif path.suffix in {".png", ".jpg", ".jpeg"}:
        from app.extraction.preprocess import read_image

        image = read_image(path)
        metadata = {"height": image.shape[0], "width": image.shape[1]}
        pages = [recognize(image)]
    else:
        raise ValueError("Unsupported format")
    if sum(len(page["content"]) for page in pages) > 4000000:
        raise OverflowError
    for index, page in enumerate(pages, 1):
        page["content"] = page["content"].replace(chr(0), "")
        page["page_number"] = index
    return {"metadata": metadata, "pages": pages}


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    try:
        result = extract(Path(sys.argv[1]))
    except FileNotFoundError:
        result = {"error": "missing_resource"}
    except OverflowError:
        result = {"error": "text_limit"}
    except Exception:  # noqa: BLE001 - isolate third-party parsers and redact their errors
        result = {"error": "extraction_failed"}
    Path(sys.argv[2]).write_text(
        json.dumps(result, ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
        errors="replace",
    )
