"""Local-only family holdout. Never replaces the runtime classifier."""

import json
from collections import defaultdict
from pathlib import Path

from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline

from app.core.config import Settings
from app.ml.classifier import features
from app.ml.encoder import encode, encoder
from app.models.vectors import MODEL, REVISION


def family(row):
    url = row["url"].lower()
    for template in ("fw4", "fw8", "p55b"):
        if "/" + template in url:
            return template
    return row["id"]


def run():
    source = Path(".cache/phase8/pilot.jsonl")
    rows = [json.loads(x) for x in source.read_text(encoding="utf8").splitlines()]
    families = {
        x["id"]: family(x)
        for x in json.loads(Path(__file__).with_name("sources.json").read_text())
    }
    grouped = defaultdict(list)
    for i, row in enumerate(rows):
        grouped[row["label"]].append(i)
    train, test = [], []
    for indices in grouped.values():
        groups = [families[rows[i]["id"]] for i in indices]
        a, b = next(
            GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=42).split(
                indices, groups=groups
            )
        )
        train.extend(indices[i] for i in a)
        test.extend(indices[i] for i in b)
    assert not {families[rows[i]["id"]] for i in train} & {
        families[rows[i]["id"]] for i in test
    }
    labels = sorted(grouped)
    y = [rows[i]["label"] for i in train]
    truth = [rows[i]["label"] for i in test]
    texts = [row["text"].strip()[:60000] for row in rows]
    result = {
        "seed": 42,
        "model": MODEL,
        "revision": REVISION,
        "labels": labels,
        "train": [rows[i]["id"] for i in train],
        "test": [rows[i]["id"] for i in test],
    }

    def score(name, clf, values):
        clf.fit([values[i] for i in train], y)
        predicted = clf.predict([values[i] for i in test])
        result[name] = {
            "metrics": classification_report(
                truth, predicted, labels=labels, output_dict=True, zero_division=0
            ),
            "confusion": confusion_matrix(truth, predicted, labels=labels).tolist(),
        }
        print(name, result[name]["metrics"]["macro avg"]["f1-score"])

    def head():
        return LogisticRegression(
            C=12, max_iter=1000, class_weight="balanced", random_state=42
        )

    score("tfidf", make_pipeline(features(), head()), texts)
    model = encoder(Settings().embedding_dir)
    score(
        "frozen_e5",
        head(),
        encode(model, [x[:300] for x in texts], query=False, batch_size=4),
    )
    Path("family-evaluation.json").write_text(
        json.dumps(result, indent=2), encoding="utf8"
    )


if __name__ == "__main__":
    run()
