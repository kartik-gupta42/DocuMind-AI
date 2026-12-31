"""Windows acceptance rehearsal. Run from the trusted source tree after packaging."""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from package_local import ROOT, inputs


def unpack(bundle, target):
    # Never execute an arbitrary archive. Match every entry against the local build.
    expected = {p.relative_to(ROOT).as_posix(): p for p in inputs()}
    with ZipFile(bundle) as archive:
        names = archive.namelist()
        if len(names) != len(expected) or set(names) != expected.keys():
            raise ValueError("Release file list differs from the current build")
        for name, original in expected.items():
            data = archive.read(name)
            if (
                original.is_symlink()
                or not original.resolve().is_relative_to(ROOT)
                or data != original.read_bytes()
            ):
                raise ValueError("Release differs from the trusted local build")
            dest = target / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)


def verify(bundle, root):
    unpack(bundle, root)
    front = root / "frontend"
    back = root / "backend"
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(
            ("DOCUMIND_", "PGPASSWORD", "PGSERVICE", "PYTHONPATH")
        )
    }
    for command in (
        ["ci", "--offline", "--ignore-scripts", "--no-audit", "--no-fund"],
        ["run", "lint"],
        ["run", "build"],
    ):
        subprocess.run(["npm.cmd", *command], cwd=front, env=env, check=True)

    # Do not copy the operating user's auth.env, passfile, uploads or database.
    source = Path(env["LOCALAPPDATA"]) / "DocuMind-AI" / "models"
    profile = root / "profile"
    models = profile / "DocuMind-AI" / "models"
    models.mkdir(parents=True)
    for name in (
        "multilingual-e5-small",
        "mmarco",
        "PP-OCRv5_mobile_det",
        "en_PP-OCRv5_mobile_rec",
        "devanagari_PP-OCRv5_mobile_rec",
    ):
        shutil.copytree(source / name, models / name)
    shutil.copyfile(source / "classifier.json", models / "classifier.json")
    env.update(
        LOCALAPPDATA=str(profile), HF_HUB_OFFLINE="1", DOCUMIND_LLM_LOCAL="false"
    )

    def run(module, *args, **extra):
        subprocess.run(
            [sys.executable, "-m", module, *args],
            cwd=back,
            env={**env, **extra},
            check=True,
        )

    run(
        "pytest",
        "-q",
        "--tb=short",
        "tests/test_recovery.py",
        "tests/test_config.py",
        "tests/test_chat.py",
        "tests/test_api.py",
        "tests/test_document_restart.py",
    )
    run(
        "tests.browser",
        DOCUMIND_BROWSER_FILTER="editorial|operator|knowledge graph|PDF text",
        DOCUMIND_VERIFY_NO_LLM="1",
    )
    run(
        "tests.browser",
        DOCUMIND_BROWSER_FILTER="live assistant",
        DOCUMIND_TEST_LLM="1",
        DOCUMIND_LLM_LOCAL="true",
        DOCUMIND_LLM_BASE_URL="http://127.0.0.1:18411/v1",
        DOCUMIND_LLM_MODEL="Qwen2.5-1.5B-Instruct",
        DOCUMIND_LLM_TEMPERATURE="0",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    with tempfile.TemporaryDirectory(prefix="documind-release-") as temp:
        verify(parser.parse_args().bundle, Path(temp))
    print("Local release rehearsal passed")
