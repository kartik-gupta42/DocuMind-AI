"""One-time local setup. Run from a real terminal with python -m app.db.provision."""

import os
import secrets
import sys
from getpass import getpass
from pathlib import Path

import psycopg
from psycopg import sql

DATABASE = "documind_ai"
RUNTIME = "documind_user"
MIGRATOR = "documind_migrator"


def provision(port: int, admin_password: str, folder: Path):
    params = {
        "host": "127.0.0.1",
        "port": port,
        "user": "postgres",
        "password": admin_password,
        "connect_timeout": 5,
        "autocommit": True,
    }
    with psycopg.connect(dbname="postgres", **params) as conn:
        if conn.info.server_version // 10000 != 18:
            raise RuntimeError("Expected PostgreSQL 18.")
        if conn.execute(
            "SELECT 1 FROM pg_database WHERE datname=%s", (DATABASE,)
        ).fetchone():
            raise RuntimeError("Database already exists. Refusing to overwrite it.")
        if conn.execute(
            "SELECT 1 FROM pg_roles WHERE rolname IN (%s,%s)", (RUNTIME, MIGRATOR)
        ).fetchone():
            raise RuntimeError("A project role already exists. Refusing to change it.")
        if not conn.execute(
            "SELECT 1 FROM pg_available_extensions WHERE name='vector'"
        ).fetchone():
            raise RuntimeError("pgvector is unavailable.")
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        # libpq matches host, port, database and role exactly. Never store admin credentials.
        with (folder / "pgpass.conf").open("x", encoding="ascii") as output:
            if os.name != "nt":
                os.fchmod(output.fileno(), 0o600)
            with conn.transaction():
                for role in (RUNTIME, MIGRATOR):
                    password = secrets.token_urlsafe(36)
                    verifier = conn.pgconn.encrypt_password(
                        password.encode(), role.encode(), b"scram-sha-256"
                    )
                    output.write(f"127.0.0.1:{port}:{DATABASE}:{role}:{password}\n")
                    conn.execute(
                        sql.SQL(
                            "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}"
                        ).format(sql.Identifier(role), sql.Literal(verifier.decode()))
                    )
                output.flush()
        conn.execute(
            "CREATE DATABASE documind_ai WITH ENCODING 'UTF8' TEMPLATE template0"
        )
    with psycopg.connect(dbname=DATABASE, **params) as conn, conn.transaction():
        conn.execute("REVOKE ALL ON DATABASE documind_ai FROM PUBLIC")
        conn.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        conn.execute("CREATE EXTENSION vector WITH SCHEMA public")
        conn.execute("CREATE SCHEMA documind AUTHORIZATION documind_migrator")
        conn.execute(
            "GRANT CONNECT ON DATABASE documind_ai TO documind_user, documind_migrator"
        )
        conn.execute("GRANT USAGE ON SCHEMA documind TO documind_user")
        conn.execute("ALTER DATABASE documind_ai SET search_path TO documind, public")
        version, distance = conn.execute(
            "SELECT extversion, '[1,2]'::vector <-> '[4,6]'::vector FROM pg_extension WHERE extname='vector'"
        ).fetchone()
        if distance != 5:
            raise RuntimeError("Vector check failed.")
    print(f"Created {DATABASE} with vector {version}. Distance check passed.")


if __name__ == "__main__":
    if not sys.stdin.isatty():
        sys.exit("Run this command in your local terminal.")
    print("DocuMind AI | PostgreSQL 18 setup on 127.0.0.1:5432")
    print("The administrator password is used only for this setup. Input stays hidden.")
    try:
        provision(
            5432,
            getpass("Password for postgres: "),
            Path(os.environ["LOCALAPPDATA"]) / "DocuMind-AI",
        )
    except psycopg.Error as exc:
        sys.exit(
            f"Setup failed: {type(exc).__name__} (SQLSTATE {exc.sqlstate}). Check administrator access."
        )
    except FileExistsError:
        sys.exit("A local credential file already exists. No password was overwritten.")
    except RuntimeError as exc:
        sys.exit(str(exc))
