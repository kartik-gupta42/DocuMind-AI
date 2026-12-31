"""Build a local source and frontend bundle. Include only allowlisted project files."""

from datetime import datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent


def inputs():
    for name in (
        "backend/app",
        "backend/migrations",
        "backend/tests",
        "frontend/src",
        "frontend/public",
        "frontend/tests",
        "frontend/dist",
    ):
        for p in (ROOT / name).rglob("*"):
            if (
                p.is_file()
                and "__pycache__" not in p.parts
                and p.suffix
                in {
                    ".py",
                    ".mako",
                    ".js",
                    ".jsx",
                    ".css",
                    ".svg",
                    ".png",
                    ".woff2",
                    ".html",
                    ".json",
                    ".jsonl",
                    ".mjs",
                    ".md",
                }
            ):
                yield p
    yield from ROOT.glob("*.md")
    for name in (
        "package_local.py",
        "verify_local.py",
        "frontend/README.md",
        "frontend/package.json",
        "frontend/package-lock.json",
        "frontend/vite.config.js",
        "frontend/index.html",
        "frontend/playwright.config.js",
        "frontend/eslint.config.js",
        "backend/family-evaluation.json",
        "backend/holdout.json",
        "backend/phase11-evaluation.json",
        "backend/phase12-evaluation.json",
        "backend/pytest.ini",
        "backend/requirements-dev.lock",
        "backend/requirements-dev.txt",
        "backend/requirements.txt",
        "backend/.env.example",
        "backend/local-chat.ps1",
        "backend/alembic.ini",
    ):
        yield ROOT / name


if __name__ == "__main__":
    from os import environ

    folder = Path(environ["LOCALAPPDATA"]) / "DocuMind-AI" / "releases"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / ("DocuMind-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".zip")
    with ZipFile(target, "x", compression=ZIP_DEFLATED) as output:
        for p in inputs():
            if (
                p.is_symlink()
                or not p.resolve().is_relative_to(ROOT)
                or p.name == ".env"
            ):
                raise ValueError("Unexpected input")
            output.write(p, p.relative_to(ROOT))
    with ZipFile(target) as archive:
        assert archive.testzip() is None
        assert {
            "frontend/dist/index.html",
            "backend/app/main.py",
            "backend/app/workers/extraction.py",
            "backend/migrations/versions/0010_graph.py",
        } <= set(archive.namelist())
        print(target, len(archive.namelist()), "verified entries")
