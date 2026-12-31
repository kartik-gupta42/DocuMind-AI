import hashlib
import logging
import os
import re
import subprocess
import sys
from pathlib import Path
from threading import BoundedSemaphore
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import event

from app.core.config import Settings

MIME = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
}
validators = BoundedSemaphore(2)
logger = logging.getLogger("documind.storage")


def private_path(settings: Settings, key: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}\.(pdf|docx|png|jpe?g)", key):
        raise HTTPException(404)
    path = settings.storage_dir / key
    if path.is_symlink() or path.resolve().parent != settings.storage_dir:
        raise HTTPException(404)
    return path


def check_name(name: str, declared: str | None):
    if (
        not name
        or len(name.encode("utf8")) > 240
        or name != name.strip()
        or name.startswith(".")
        or re.search(r'[<>:"/\\|?*\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]', name)
        or re.match(r"(?i)^(con|prn|aux|nul|com[1-9]|lpt[1-9])\s*\.", name)
    ):
        raise HTTPException(422)
    kind = name.rpartition(".")[2].lower()
    if (
        "." not in name
        or kind not in MIME
        or declared not in (None, "application/octet-stream", MIME[kind])
    ):
        raise HTTPException(415)
    return kind


def validate(path, kind):
    with validators:
        try:
            proc = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    str(Path(__file__).with_name("validate.py")),
                    str(path),
                    kind,
                ],
                check=False,
                timeout=12,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env={
                    k: v
                    for k, v in os.environ.items()
                    if k.upper()
                    in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH", "LOCALAPPDATA"}
                },
            )
        except subprocess.TimeoutExpired as exc:
            raise HTTPException(422) from exc
    if proc.returncode != 0:
        raise HTTPException(422)


def store(db, upload, settings):
    kind = check_name(upload.filename or "", upload.content_type)
    settings.storage_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = private_path(settings, uuid4().hex + "." + kind)
    digest = hashlib.sha256()
    size = 0
    with path.open("xb") as output:
        event.listen(
            db,
            "after_rollback",
            lambda session: path.unlink(missing_ok=True),
            once=True,
        )
        if os.name != "nt":
            os.fchmod(output.fileno(), 0o600)
        while chunk := upload.file.read(65536):
            size += len(chunk)
            if size > settings.max_upload_bytes:
                raise HTTPException(413)
            digest.update(chunk)
            output.write(chunk)
    if not size:
        raise HTTPException(422)
    validate(path, kind)
    return {
        "storage_key": path.name,
        "size_bytes": size,
        "sha256": digest.hexdigest(),
        "media_type": MIME[kind],
    }


def stage_delete(db, path):
    if not path.exists():
        return
    pending = path.with_suffix(".deleting")
    path.rename(pending)
    event.listen(db, "after_rollback", lambda session: pending.rename(path), once=True)

    def cleanup(session):
        try:
            pending.unlink()
        except OSError:
            logger.error("Deferred private file cleanup required for %s", pending.name)

    event.listen(db, "after_commit", cleanup, once=True)
