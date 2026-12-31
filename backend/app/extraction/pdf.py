import pymupdf


def read_pdf(path, recognize):
    with pymupdf.open(path) as pdf:
        if pdf.needs_pass or pdf.page_count > 100:
            raise ValueError("Unsupported PDF")
        meta = {key: value[:500] for key, value in pdf.metadata.items() if value}
        pages = []
        for page in pdf:
            text = page.get_text("text", sort=True).strip()
            count = sum(c.isalnum() for c in text)
            # A short title is usable. A tiny footer on a scanned sheet is not.
            scan = count < 24 and any(
                (pymupdf.Rect(image["bbox"]) & page.rect).get_area()
                > page.rect.get_area() * 0.35
                for image in page.get_image_info()
            )
            if count and not scan and text.count("\ufffd") < max(1, count / 5):
                # Preserve bounded ruled-table layouts without duplicating text in search.
                if (
                    len(meta.get("tables", [])) < 25
                    and 2 <= len(page.get_drawings()) <= 800
                ):
                    try:
                        for table in page.find_tables().tables:
                            if (
                                table.row_count * table.col_count <= 400
                                and len(meta.get("tables", [])) < 25
                            ):
                                meta.setdefault("tables", []).append(
                                    {
                                        "page": page.number + 1,
                                        "rows": [
                                            [(v or "")[:100] for v in row]
                                            for row in table.extract()
                                        ],
                                    }
                                )
                    except (
                        ValueError,
                        RuntimeError,
                        IndexError,
                        TypeError,
                        AttributeError,
                    ):
                        pass
                pages.append({"content": text, "method": "digital"})
                continue
            scale = min(2.75, 2400 / max(page.rect.width, page.rect.height))
            pix = page.get_pixmap(
                matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY
            )
            import numpy as np

            image = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                pix.height, pix.width
            )
            if image.std() < 1:
                pages.append(
                    {"content": text, "method": "digital" if text else "blank"}
                )
            else:
                pages.append(recognize(image))
        return meta, pages
