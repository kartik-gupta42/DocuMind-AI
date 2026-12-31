"""Strict span and label evaluation on human-annotated page JSONL."""

import json
import sys
from pathlib import Path

from app.ml.entities import analyze


def evaluate(rows):
    tp = fp = fn = 0
    for row in rows:
        text = row["text"]
        gold = {(x["start"], x["end"], x["label"]) for x in row["entities"]}
        if any(not 0 <= a < b <= len(text) for a, b, _ in gold):
            raise ValueError("Invalid span")
        actual = {
            (x["start_offset"], x["end_offset"], x["label"])
            for x in analyze([(1, text)])
            if x["label"] != "Keyword"
        }
        tp += len(gold & actual)
        fp += len(actual - gold)
        fn += len(gold - actual)
    if tp + fn == 0:
        raise ValueError("Missing labels")
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": tp / max(1, tp + fp),
        "recall": tp / (tp + fn),
        "f1": 2 * tp / (2 * tp + fp + fn),
    }


if __name__ == "__main__":
    print(
        json.dumps(
            evaluate(
                json.loads(line)
                for line in Path(sys.argv[1]).read_text(encoding="utf8").splitlines()
                if line.strip()
            )
        )
    )
