import os
import re
from functools import lru_cache
from statistics import mean

from app.extraction.models import DET, FILES, HINDI, REC, ROOT


@lru_cache(maxsize=2)
def engine(rec=REC):
    if not all((ROOT / name / part).is_file() for name in (DET, rec) for part in FILES):
        raise FileNotFoundError("Missing model")
    os.environ["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"] = "True"
    from paddleocr import PaddleOCR

    return PaddleOCR(
        text_detection_model_name=DET,
        text_detection_model_dir=str(ROOT / DET),
        text_recognition_model_name=rec,
        text_recognition_model_dir=str(ROOT / rec),
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        device="cpu",
        enable_mkldnn=False,
        cpu_threads=2,
    )


def recognize(gray):
    english = local = None
    try:
        english = read(gray, REC)
    except ValueError:
        pass
    if (ROOT / HINDI).is_dir():
        try:
            local = read(gray, HINDI)
        except Exception:
            if english is None:
                raise
    if (
        local
        and len(re.findall(r"[\u0900-\u097f]", local["content"])) >= 3
        and (not english or local["confidence"] >= english["confidence"])
    ):
        return local
    if english:
        return english
    raise ValueError("No readable text")


def read(gray, rec):
    import numpy as np

    from app.extraction.preprocess import enhance

    if gray.std() < 1:
        raise ValueError("Blank image")
    image = enhance(gray)
    best = None
    # Try quarter turns only when the initial recognition is uncertain.
    for turn in (0, 2, 1, 3):
        result = next(
            iter(
                engine(rec).predict(
                    np.ascontiguousarray(np.rot90(image, turn)),
                    text_rec_score_thresh=0.35,
                )
            )
        )
        lines = [
            (text.strip(), float(score))
            for text, score in zip(
                result["rec_texts"], result["rec_scores"], strict=True
            )
            if text.strip()
        ]
        if not lines:
            continue
        confidence = mean(score for _, score in lines)
        quality = sum(len(text) * score for text, score in lines)
        if best is None or quality > best[0]:
            best = (
                quality,
                {
                    "content": "\n".join(text for text, _ in lines),
                    "method": "ocr",
                    "confidence": confidence,
                    "locator": f"Rotation {turn * 90} degrees CCW ({rec})",
                },
            )
        if confidence >= 0.85:
            break
    if not best:
        raise ValueError("No readable text")
    return best[1]
