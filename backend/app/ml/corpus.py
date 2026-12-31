"""Rebuild the local pilot dataset from the vetted manifest. No user uploads."""

import hashlib
import json
import re
from pathlib import Path
from urllib.request import urlopen

import pymupdf

CACHE = Path(".cache/phase8")


def prepare():
    CACHE.mkdir(parents=True, exist_ok=True)
    rows = []
    for record in json.loads(Path(__file__).with_name("sources.json").read_text()):
        path = CACHE / (record["id"] + ".pdf")
        if path.exists():
            data = path.read_bytes()
        else:
            with urlopen(record["url"], timeout=60) as response:
                data = response.read(15_000_000)
        if hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise ValueError("Review changed source: " + record["id"])
        if not path.exists():
            path.write_bytes(data)
        with pymupdf.open(path) as pdf:
            text = "\n".join(
                pdf[n].get_text(sort=True) for n in range(min(4, len(pdf)))
            )
        if record["label"] == "Resume":
            text = re.sub(r"\S+@\S+|https?://\S+|[\d().+ -]{9,}", " ", text)
            text = "\n".join(text.splitlines()[3:])
        rows.append(
            json.dumps({"id": record["id"], "label": record["label"], "text": text})
        )
    (CACHE / "pilot.jsonl").write_text("\n".join(rows), encoding="utf8")
    print(len(rows), "source documents verified")


if __name__ == "__main__":
    prepare()
