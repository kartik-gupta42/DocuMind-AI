"""Offline, local PostgreSQL and original-file snapshots for matching schema versions."""

import argparse
import hashlib
import json
from pathlib import Path
from shutil import copyfile

from psycopg import sql
from sqlalchemy import select, text

from app.core.config import Settings
from app.db.session import database_engine
from app.models import Base, Document
from app.storage.files import private_path

TABLES = [
    table.name for table in Base.metadata.sorted_tables if table.name != "auth_sessions"
]


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def revision(conn):
    return conn.scalar(text("select version_num from alembic_version"))


def transfer(conn, folder, restore):
    with conn.connection.driver_connection.cursor() as cursor:
        for name in TABLES:
            stmt = sql.SQL(
                "COPY documind.{} FROM STDIN (FORMAT binary)"
                if restore
                else "COPY documind.{} TO STDOUT (FORMAT binary)"
            ).format(sql.Identifier(name))
            with (
                (folder / (name + ".bin")).open("rb" if restore else "xb") as file,
                cursor.copy(stmt) as stream,
            ):
                if restore:
                    while chunk := file.read(1024 * 1024):
                        stream.write(chunk)
                else:
                    for buf in stream:
                        file.write(buf)


def originals(conn, settings, folder, restore):
    count = 0
    for key, expected in conn.execute(select(Document.storage_key, Document.sha256)):
        live = private_path(settings, key)
        backup = folder / key
        src, dest = (backup, live) if restore else (live, backup)
        if src.is_symlink() or digest(src) != expected or dest.exists():
            raise ValueError("Missing or inconsistent file")
        copyfile(src, dest)
        if digest(dest) != expected:
            raise ValueError("Failed file verification")
        count += 1
    return count


def archive(settings, folder, restore=False):
    folder = folder.resolve()
    if folder.is_relative_to(settings.storage_dir) or folder.is_relative_to(
        Path(__file__).resolve().parents[3] / "frontend"
    ):
        raise ValueError(
            "Choose a private directory outside the app and original files"
        )
    manifest = folder / "manifest.json"
    engine = database_engine(settings, migration=True)
    try:
        with engine.begin() as conn:
            if restore:
                data = json.loads(manifest.read_text())
                if data["revision"] != revision(conn) or set(data["tables"]) != set(
                    TABLES
                ):
                    raise ValueError("Schema mismatch")
                for name in TABLES:
                    if digest(folder / (name + ".bin")) != data["tables"][name]:
                        raise ValueError("Backup checksum mismatch")
                for table in Base.metadata.sorted_tables:
                    if conn.execute(select(table.c.id).limit(1)).first():
                        raise ValueError("Restore requires an empty database")
                settings.storage_dir.mkdir(parents=True, exist_ok=False)
                transfer(conn, folder, True)
                count = originals(conn, settings, folder, True)
                if count != data["originals"]:
                    raise ValueError("Original file count mismatch")
            else:
                conn.execute(
                    text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                )
                folder.mkdir(parents=True, exist_ok=False, mode=0o700)
                transfer(conn, folder, False)
                count = originals(conn, settings, folder, False)
                manifest.write_text(
                    json.dumps(
                        {
                            "revision": revision(conn),
                            "originals": count,
                            "tables": {
                                name: digest(folder / (name + ".bin"))
                                for name in TABLES
                            },
                        }
                    )
                )
            return count
    finally:
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["backup", "restore"])
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        print(
            "Original files verified",
            archive(Settings(), args.folder, args.operation == "restore"),
        )
    except Exception as exc:  # noqa: BLE001 - keep file paths and database details private
        raise SystemExit(
            "Archive operation failed: "
            + type(exc).__name__
            + ". Check prerequisites and use a fresh destination."
        ) from None
