"""Optional multilingual pair scoring. Never download weights during a request."""

from functools import lru_cache
from threading import Lock

from app.ml.encoder import ModelUnavailable, install, valid

MODEL = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
REVISION = "1427fd652930e4ba29e8149678df786c240d8825"
FILES = {
    "model.safetensors": "5daeca2481a76b5976a2bdc32f0a78532b6716da4f8cd3ff59460ef8d2f359b4",
    "config.json": "cc2cfe51aa3fd759d21d21acf5dfd6994aa67a3c9210636d22e143699d336c77",
    "special_tokens_map.json": "378eb3bf733eb16e65792d7e3fda5b8a4631387ca04d2015199c4d4f22ae554d",
    "tokenizer_config.json": "e7fbfbfa6347b4e414c1cee50d142e2c2f9a895dad68b068ae83a8b564c3837e",
    "sentencepiece.bpe.model": "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865",
    "tokenizer.json": "62c24cdc13d4c9952d63718d6c9fa4c287974249e16b7ade6d5a85e7bbb75626",
}
_lock = Lock()


@lru_cache(maxsize=1)
def load(root):
    folder = root / REVISION
    if not all(valid(folder / key, digest) for key, digest in FILES.items()):
        raise ModelUnavailable("Missing reranker")
    import torch
    from sentence_transformers import CrossEncoder

    torch.set_num_threads(min(4, torch.get_num_threads()))
    return CrossEncoder(
        str(folder), device="cpu", local_files_only=True, trust_remote_code=False
    )


def scores(root, query, passages):
    import numpy as np

    with _lock:
        model = load(root)
        values = np.asarray(
            model.predict(
                [(query, p) for p in passages], batch_size=4, show_progress_bar=False
            )
        ).reshape(-1)
        if len(values) != len(passages) or not np.isfinite(values).all():
            raise ValueError("Invalid pair scores")
        return values.tolist()


if __name__ == "__main__":
    from app.core.config import Settings

    root = Settings().reranker_dir
    try:
        install(root, files=FILES, model=MODEL, revision=REVISION)
        load(root)
        print("Verified", MODEL, REVISION)
    except (OSError, ModelUnavailable, ImportError, RuntimeError, ValueError) as exc:
        raise SystemExit(
            f"Reranker setup failed ({type(exc).__name__}). Check dependencies and connectivity."
        ) from None
