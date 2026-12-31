"""Install the pinned CPU models explicitly, never during an upload."""

import hashlib
import io
import os
import tarfile
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(os.getenv("LOCALAPPDATA", Path.home())) / "DocuMind-AI" / "models"
DET = "PP-OCRv5_mobile_det"
REC = "en_PP-OCRv5_mobile_rec"
HINDI = "devanagari_PP-OCRv5_mobile_rec"
FILES = ("inference.json", "inference.yml", "inference.pdiparams")
DIGESTS = {
    HINDI: "ac8279d27fc7e8cda559364f9a3c506f43984cf6ba5e1b7a06450458bfe07dfb",
    DET: "50446e5d01ac2a73d5319c89513281f6578414c888c602f9af13f93feefffc58",
    REC: "e595b4cf2ffad19fbb5a61ba345d63939577a3ab8717b6e5995642590c9101b4",
}


def install(only=None, local=None):
    for name, digest in DIGESTS.items():
        if only and name != only:
            continue
        url = f"https://paddle-model-ecology.bj.bcebos.com/paddlex/official_inference_model/paddle3.0.0/{name}_infer.tar"
        if local:
            data = Path(local).read_bytes()
        else:
            with urlopen(url, timeout=120) as response:
                data = response.read(20000000)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Unexpected archive for {name}")
        folder = ROOT / name
        folder.mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            for filename in FILES:
                member = archive.extractfile(f"{name}_infer/{filename}")
                (folder / filename).write_bytes(member.read())
        print("Installed", name)


if __name__ == "__main__":
    install()
