"""Disposable, loopback-only PostgreSQL for integration tests. Never accepts an external URL."""

import os
import secrets
import socket
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

from app.db.provision import provision


@contextmanager
def temporary_postgres(*, controls=None):
    binary = Path(os.getenv("PG18_BIN", r"C:\Program Files\PostgreSQL\18\bin"))

    def run(name, *args):
        subprocess.run(
            [str(binary / name), *args], check=True, stdout=subprocess.DEVNULL
        )

    with tempfile.TemporaryDirectory(prefix="documind-pg18-") as temp:
        root = Path(temp)
        data = root / "data"
        secret = secrets.token_hex(32)
        pw = root / "init.pw"
        pw.write_text(secret + "\n", encoding="ascii")
        run(
            "initdb.exe",
            "-D",
            data,
            "-U",
            "postgres",
            "-A",
            "scram-sha-256",
            "--pwfile=" + str(pw),
            "--no-sync",
            "--locale=C",
            "-E",
            "UTF8",
        )
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]

        def stop():
            run("pg_ctl.exe", "-D", data, "-m", "fast", "-w", "stop")

        def start():
            run(
                "pg_ctl.exe",
                "-D",
                data,
                "-l",
                root / "test.log",
                "-o",
                f"-h 127.0.0.1 -p {port}",
                "-w",
                "start",
            )

        try:
            start()
            provision(port, secret, root)
            if controls is not None:
                # Only expose operations bound to this disposable cluster.
                controls.update(stop=stop, start=start)
            yield port, root / "pgpass.conf"
        finally:
            if (data / "postmaster.pid").exists():
                stop()
