"""Fit and evaluate one stratified holdout. Export exactly the evaluated model."""

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import get_args

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline

from app.core.config import Settings
from app.ml.classifier import REVIEW, Category, encode, features, load


def train(source, output, threshold, seed=42):
    rows = [
        json.loads(line)
        for line in source.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]
    labels = list(get_args(Category))
    counts = Counter(r["label"] for r in rows)
    if set(counts) != set(labels) or min(counts.values()) < 3:
        raise ValueError(
            "Supply at least three independent documents for each of the seven labels."
        )
    texts = [r["text"].strip()[:60000] for r in rows]
    ids = [r["id"] for r in rows]
    if (
        len(set(ids)) != len(rows)
        or not all(texts)
        or len({" ".join(s.casefold().split()) for s in texts}) != len(rows)
    ):
        raise ValueError(
            "Remove empty texts, repeated IDs and duplicate documents before splitting."
        )
    y = [r["label"] for r in rows]
    train_ids, test_ids = [], []
    for label in labels:
        group = [i for i, value in enumerate(y) if label == value]
        a, b = train_test_split(group, test_size=0.25, random_state=seed)
        train_ids.extend(a)
        test_ids.extend(b)
    model = make_pipeline(
        features(),
        LogisticRegression(
            C=12, max_iter=1000, class_weight="balanced", random_state=seed
        ),
    )
    model.fit([texts[i] for i in train_ids], [y[i] for i in train_ids])
    holdout = [texts[i] for i in test_ids]
    truth = [y[i] for i in test_ids]
    output.parent.mkdir(exist_ok=True, parents=True)
    temp = output.with_suffix(".tmp")
    temp.write_bytes(encode(model))
    restored, version = load(temp, temp.stat().st_mtime_ns)
    scores = restored.predict_proba(holdout)
    np.testing.assert_allclose(scores, model.predict_proba(holdout))
    predicted = restored.predict(holdout)
    decision = [
        str(p) if score >= threshold and seen else REVIEW
        for p, score, seen in zip(
            predicted,
            scores.max(axis=1),
            restored[0].transform(holdout).getnnz(axis=1),
            strict=True,
        )
    ]
    report = {
        "version": version,
        "seed": seed,
        "train": len(train_ids),
        "test": len(test_ids),
        "counts": dict(counts),
        "metrics": classification_report(
            truth, predicted, labels=labels, output_dict=True, zero_division=0
        ),
        "labels": labels,
        "confusion_matrix": confusion_matrix(truth, predicted, labels=labels).tolist(),
        "threshold": threshold,
        "review": decision.count(REVIEW),
        "held_out": [
            {
                "id": ids[i],
                "actual": y[i],
                "prediction": str(predicted[j]),
                "confidence": float(scores[j].max()),
                "decision": decision[j],
            }
            for j, i in enumerate(test_ids)
        ],
    }
    temp.replace(output)
    return report


if __name__ == "__main__":
    settings = Settings()
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, default=settings.classifier_path)
    args = parser.parse_args()
    print(
        json.dumps(
            train(args.source, args.output, settings.classification_threshold), indent=2
        )
    )
