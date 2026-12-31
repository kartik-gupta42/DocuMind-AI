"""Pinned, offline multilingual E5. Download explicitly with python -m app.ml.encoder."""

import hashlib
import os
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock
from urllib.request import urlopen

from app.models.vectors import DIMENSIONS, MODEL, REVISION

FILES = {
    "model.safetensors": "1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477",
    "config.json": "69137736cab8b8903a07fe8afaafdda25aac55415a12a55d1bffa9f581abf959",
    "1_Pooling/config.json": "987f7a67a38fa564c849bb5d277c52ab9088a84368fc0be31a354125aebb12a0",
    "modules.json": "c6e29747481e8b5dd2b58401966aeac910de39092f90cda9a704b1545f902b04",
    "sentence_bert_config.json": "948201d8329907aae938fa62f9ceeed53f5694dacc2b87b9f3b78b37ee986529",
    "special_tokens_map.json": "d05497f1da52c5e09554c0cd874037a083e1dc1b9cfd48034d1c717f1afc07a7",
    "tokenizer_config.json": "a1d6bc8734a6f635dc158508bef000f8e2e5a759c7d92f984b2c86e5ff53425b",
    "sentencepiece.bpe.model": "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865",
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
}


class ModelUnavailable(RuntimeError):
    pass


def valid(path, digest):
    if not path.is_file():
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == digest


def install(root, *, files=FILES, model=MODEL, revision=REVISION):
    for name, digest in files.items():
        target = root / revision / name
        if valid(target, digest):
            continue
        target.parent.mkdir(exist_ok=True, parents=True)
        with NamedTemporaryFile(dir=target.parent, delete=False) as file:
            temp = Path(file.name)
        try:
            with (
                urlopen(
                    f"https://huggingface.co/{model}/resolve/{revision}/{name}",
                    timeout=300,
                ) as response,
                temp.open("wb") as output,
            ):
                while data := response.read(1024 * 1024):
                    output.write(data)
                    if output.tell() > 480000000:
                        raise ModelUnavailable("Unexpected download size")
            if not valid(temp, digest):
                raise ModelUnavailable("Checksum mismatch for " + name)
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)


_model_lock = RLock()


def encoder(root):
    with _model_lock:
        return _cached_encoder(root)


@lru_cache(maxsize=1)
def _cached_encoder(root):
    folder = root / REVISION
    try:
        if not all(valid(folder / key, digest) for key, digest in FILES.items()):
            raise ModelUnavailable("Install the pinned model")
        os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
        import torch
        from sentence_transformers import SentenceTransformer

        torch.set_num_threads(min(4, torch.get_num_threads()))
        model = SentenceTransformer(
            str(folder), device="cpu", local_files_only=True, trust_remote_code=False
        )
        if model.get_embedding_dimension() != DIMENSIONS or model.max_seq_length < 512:
            raise ModelUnavailable("Incompatible model")
        return model
    except Exception as exc:
        raise ModelUnavailable("Local model unavailable") from exc


def encode(model, texts, batch_size=8, *, query=False):
    with _model_lock:
        return _encode(model, texts, batch_size, query=query)


def _encode(model, texts, batch_size=8, *, query=False):
    import numpy as np

    prefix = "query: " if query else "passage: "
    values = [prefix + s for s in texts]
    if not query and any(
        len(ids) > model.max_seq_length
        for ids in model.tokenizer(values, truncation=False)["input_ids"]
    ):
        raise ValueError("Passage exceeds the token budget")
    vectors = model.encode(
        values,
        batch_size=batch_size,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    if vectors.shape != (len(texts), DIMENSIONS) or not np.allclose(
        np.linalg.norm(vectors, axis=1), 1, atol=1e-5
    ):
        raise ValueError("Invalid embedding batch")
    return vectors


if __name__ == "__main__":
    from app.core.config import Settings

    root = Settings().embedding_dir
    try:
        install(root)
        print(MODEL, REVISION, encoder(root).get_embedding_dimension())
    except (OSError, ModelUnavailable) as exc:
        raise SystemExit(
            f"Installation failed ({type(exc).__name__}). Check connectivity, disk and dependencies, then rerun."
        ) from None
