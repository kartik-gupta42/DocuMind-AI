"""Single PostgreSQL-backed extraction consumer. No API transaction spans parsing."""

import json
import logging
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from app.models import Document, DocumentPage, ProcessingJob
from app.storage.files import private_path
from app.workers.embeddings import embed_next
from app.workers.understanding import understand_next

log = logging.getLogger(__name__)
RUNNER = Path(__file__).resolve().parents[1] / "extraction" / "run.py"
LOCK_ID = 710049321


def parse(settings, key, stop):
    path = private_path(settings, key)
    if not path.is_file():
        return {"error": "missing_resource"}
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "SYSTEMROOT",
            "WINDIR",
            "TEMP",
            "TMP",
            "PATH",
            "LOCALAPPDATA",
            "USERPROFILE",
            "HOME",
            "APPDATA",
            "PROGRAMDATA",
            "COMSPEC",
            "PATHEXT",
            "HOMEDRIVE",
            "HOMEPATH",
            "NUMBER_OF_PROCESSORS",
        }
    }
    with TemporaryDirectory() as folder:
        result = Path(folder) / "result.json"
        with subprocess.Popen(
            [sys.executable, "-I", str(RUNNER), str(path), str(result)],
            env=env,
            cwd=folder,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ) as child:
            for _ in range(2400):
                if child.poll() is not None:
                    break
                if stop.wait(0.25):
                    child.kill()
                    return None
            else:
                child.kill()
                return {"error": "timeout"}
        if child.returncode or not result.exists():
            return {"error": "extraction_failed"}
        return json.loads(result.read_text(encoding="utf8"))


def finish(sessions, doc_id, job_id, result):
    with sessions.begin() as db:
        doc = db.get(Document, doc_id, with_for_update=True)
        if doc is None:
            return
        job = db.get(ProcessingJob, job_id, with_for_update=True)
        if not job or job.status != "running":
            return
        job.finished_at = func.clock_timestamp()
        if "error" in result:
            doc.status = job.status = "failed"
            job.error_code = result["error"]
            return
        db.execute(delete(DocumentPage).where(DocumentPage.document_id == doc_id))
        db.add_all(DocumentPage(document_id=doc_id, **row) for row in result["pages"])
        doc.file_metadata = {
            **result["metadata"],
            **{k: v for k, v in doc.file_metadata.items() if k == "version_group"},
        }
        text = " ".join(row["content"][:4000] for row in result["pages"])
        devanagari = sum(0x0900 <= ord(c) <= 0x097F for c in text)
        latin = sum(c.isascii() and c.isalpha() for c in text)
        doc.language = (
            "mixed"
            if min(devanagari, latin) > 0.1 * max(devanagari, latin)
            else "hi"
            if devanagari
            else "en"
            if latin
            else None
        )
        db.add(ProcessingJob(kind="understand", document_id=doc_id))
        doc.status = "ready"
        job.status = "completed"


def process_next(app, stop, only=None):
    sessions = app.state.sessions
    # Hold a transaction-scoped leader lock on a separate connection. PostgreSQL
    # releases it on disconnect so the next worker may reclaim interrupted jobs.
    with sessions.begin() as leader:
        if not leader.scalar(select(func.pg_try_advisory_xact_lock(LOCK_ID))):
            return False
        with sessions.begin() as db:
            query = (
                select(Document, ProcessingJob)
                .join(ProcessingJob)
                .where(
                    ProcessingJob.kind == "extract",
                    ProcessingJob.status.in_(["pending", "running"]),
                    Document.status.in_(["pending", "processing"]),
                )
            )
            if only:
                query = query.where(Document.id == only)
            row = db.execute(
                query.order_by(ProcessingJob.created_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            ).first()
            if not row:
                return False
            doc, job = row
            doc_id, job_id, key = doc.id, job.id, doc.storage_key
            doc.status = "processing"
            job.status = "running"
            job.started_at = func.clock_timestamp()
            job.attempts += 1
        try:
            # Keep the parser result across transient database failures.
            result = None
            for retry in range(3):
                try:
                    if result is None:
                        result = parse(app.state.settings, key, stop)
                    if result is not None:
                        finish(sessions, doc_id, job_id, result)
                    break
                except (OperationalError, OSError) as exc:
                    if retry == 2:
                        raise
                    log.warning(
                        "Transient extraction error %s for job %s",
                        type(exc).__name__,
                        job_id,
                    )
                    if stop.wait(0.5 * (retry + 1)):
                        return True
        except (
            SQLAlchemyError,
            OSError,
            ValueError,
            HTTPException,
            subprocess.SubprocessError,
        ) as exc:
            log.warning("Extraction failed for job %s (%s)", job_id, type(exc).__name__)
            finish(sessions, doc_id, job_id, {"error": "extraction_failed"})
        return True


def start(app, stage="extraction"):
    stop = Event()

    def loop():
        while not stop.is_set():
            try:
                if stage == "embeddings":
                    worked = embed_next(app, stop)
                elif stage == "understanding":
                    worked = understand_next(app)
                else:
                    worked = process_next(app, stop)
                if not worked:
                    stop.wait(1)
            except SQLAlchemyError:
                log.warning("%s queue unavailable", stage)
                stop.wait(5)

    thread = Thread(target=loop, name=stage, daemon=True)
    thread.start()
    return stop, thread
