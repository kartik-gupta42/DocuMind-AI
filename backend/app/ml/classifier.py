"""Versioned JSON model. Never deserialize pickle or accept models via HTTP."""

import hashlib
import json
from functools import lru_cache
from typing import Literal

Category = Literal[
    "Research Paper",
    "Invoice",
    "Certificate",
    "Legal Document",
    "Resume",
    "Report",
    "Other",
]
REVIEW = "Needs Review"


def features(vocabulary=None):
    from sklearn.feature_extraction.text import TfidfVectorizer

    return TfidfVectorizer(
        stop_words="english",
        lowercase=True,
        sublinear_tf=True,
        ngram_range=(1, 2),
        max_features=30000,
        vocabulary=vocabulary,
        strip_accents="unicode",
    )


def encode(pipeline):
    tf, lr = pipeline.steps[0][1], pipeline.steps[1][1]
    data = {
        "format": 1,
        "terms": tf.get_feature_names_out().tolist(),
        "idf": tf.idf_.tolist(),
        "classes": lr.classes_.tolist(),
        "coef": lr.coef_.tolist(),
        "intercept": lr.intercept_.tolist(),
    }
    return json.dumps(
        data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()


@lru_cache(maxsize=2)
def load(path, mtime):
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline

    raw = path.read_bytes()
    data = json.loads(raw)
    if data["format"] != 1:
        raise ValueError("Unsupported model")
    tf = features(data["terms"])
    tf.idf_ = np.array(data["idf"])
    lr = LogisticRegression()
    lr.classes_ = np.asarray(data["classes"])
    lr.coef_ = np.array(data["coef"])
    lr.intercept_ = np.array(data["intercept"])
    lr.n_features_in_ = len(tf.idf_)
    return make_pipeline(tf, lr), "tfidf-lr-v1-" + hashlib.sha256(raw).hexdigest()[:16]


def predict(text, path, threshold):
    if not path.is_file():
        return REVIEW, None, None
    pipeline, version = load(path, path.stat().st_mtime_ns)
    x = pipeline[0].transform([text[:60000]])
    if not x.nnz:
        return REVIEW, None, version
    scores = pipeline[1].predict_proba(x)[0]
    top = int(scores.argmax())
    score = float(scores[top])
    return (
        (str(pipeline.classes_[top]) if score >= threshold else REVIEW),
        score,
        version,
    )
