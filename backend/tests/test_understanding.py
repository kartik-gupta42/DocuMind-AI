import json
from pathlib import Path
from threading import Event
from uuid import UUID

import pytest

from app.main import create_app
from app.ml.classifier import REVIEW, predict
from app.ml.entities import analyze
from app.ml.train import train
from app.workers.extraction import process_next
from app.workers.understanding import understand_next
from tests.test_documents import BASE, client, register, sample, send
from tests.test_extraction import anyio_backend  # noqa: F401

CACHE = Path(".cache/phase8")


@pytest.fixture(scope="module")
def pilot(tmp_path_factory):
    if not (CACHE / "pilot.jsonl").is_file():
        pytest.skip("Run python -m app.ml.corpus for the real-document tests")
    output = tmp_path_factory.mktemp("classifier") / "classifier.json"
    report = train(CACHE / "pilot.jsonl", output, 0.45)
    yield output, report
    output.unlink(missing_ok=True)


def test_model_threshold_and_evaluation(pilot):
    path, report = pilot
    assert sum(map(sum, report["confusion_matrix"])) == report["test"]
    assert report["test"] + report["train"] == 51
    assert predict("", path, 0)[0] == REVIEW
    assert predict("invoice", path, 1)[0] == REVIEW
    assert predict("invoice", path.with_suffix(".missing"), 0) == (REVIEW, None, None)
    for line in (CACHE / "pilot.jsonl").read_text(encoding="utf8").splitlines():
        row = json.loads(line)
        if row["id"] == "Invoice2c":
            cat, score, version = predict(row["text"], path, 0.45)
            assert cat == REVIEW and 0 < score < 0.45 and version == report["version"]


def test_ner_rules_offsets_and_phrases():
    text = "John Smith visited New York and Microsoft on January 20, 2025. Contact test@example.com or +1 212-555-1234. Total $1,250.00. Machine learning algorithms improve document classification. Machine learning algorithms improve accuracy."
    rows = analyze([(5, text + " test@example.com"), (6, "test@example.com")])
    assert {r["label"] for r in rows} == {
        "Person",
        "Organization",
        "Location",
        "Date",
        "Email",
        "Phone",
        "Money",
        "Keyword",
    }
    assert any(r["value"].lower() == "machine learning algorithms" for r in rows)
    assert [r["page_id"] for r in rows if r["label"] == "Email"] == [5, 6]
    for row in rows:
        source = text if row["page_id"] == 5 else "test@example.com"
        assert source[row["start_offset"] : row["end_offset"]] == row["value"]
        assert row["value"].lower() not in {"and", "the", "on", "or"}


@pytest.mark.postgres
@pytest.mark.anyio
@pytest.mark.parametrize(
    "source", ["Research9", "Invoice2c", "Certificate1", "Resume1"]
)
async def test_public_pipeline(workspace, pilot, source):
    app, api = workspace
    model, report = pilot
    app.state.settings = app.state.settings.model_copy(
        update={"classifier_path": model, "classification_threshold": 0.45}
    )
    holdout = next(r for r in report["held_out"] if r["id"] == source)
    result = await send(api, source + ".pdf", (CACHE / (source + ".pdf")).read_bytes())
    assert result.status_code == 201, result.status_code
    uid = UUID(result.json()["id"])
    path = BASE + "/" + str(uid)
    assert process_next(app, Event(), uid)
    endpoint = path + "/understanding"
    assert (await api.get(endpoint)).json()["status"] == "pending"
    assert understand_next(app, uid)
    state = (await api.get(endpoint)).json()
    assert state["status"] == "completed"
    assert state["model_version"] == report["version"]
    assert 0 < state["confidence"] <= 1
    print(source, state["category"], state["confidence"])
    assert state["category"] in {holdout["actual"], REVIEW}
    assert state["entities"]
    pages = (await api.get(path + "/extraction")).json()["pages"]
    for entity in state["entities"]:
        assert (
            pages[entity["page"] - 1]["content"][entity["start"] : entity["end"]]
            == entity["text"]
        )
    assert not understand_next(app, uid)
    other_app = create_app(app.state.settings)
    async with other_app.router.lifespan_context(other_app), client(other_app) as other:
        assert (await other.get(endpoint)).status_code == 401
        await register(other)
        assert (await other.get(endpoint)).status_code == 404
        assert (
            await other.patch(path + "/category", json={"category": "Other"})
        ).status_code == 404
        assert (await other.post(endpoint + "/retry", json={})).status_code == 404
        other.cookies.clear()
        other.cookies.update(api.cookies)
        assert (await other.get(endpoint)).json() == state
    assert (
        await api.patch(path + "/category", json={"category": "Unknown"})
    ).status_code == 422
    assert (
        await api.patch(path + "/category", json={"category": "Other"})
    ).status_code == 200
    corrected = (await api.get(endpoint)).json()
    assert corrected == dict(state, override="Other")
    assert (
        await api.patch(path + "/category", json={"category": None})
    ).status_code == 200
    assert (await api.delete(path)).status_code == 204
    assert (await api.get(endpoint)).status_code == 404


@pytest.mark.postgres
@pytest.mark.anyio
async def test_failed_analysis_keeps_pages(workspace, tmp_path):
    app, api = workspace
    bad = tmp_path / "corrupt.json"
    bad.write_text("invalid")
    settings = app.state.settings
    app.state.settings = settings.model_copy(update={"classifier_path": bad})
    result = await send(api, "source.pdf", sample("pdf"))
    uid = UUID(result.json()["id"])
    path = BASE + "/" + str(uid)
    assert process_next(app, Event(), uid)
    pages = (await api.get(path + "/extraction")).json()
    assert understand_next(app, uid)
    assert (await api.get(path + "/understanding")).json()["status"] == "failed"
    assert (await api.get(path + "/extraction")).json() == pages
    bad.unlink()
    app.state.settings = settings
    assert (await api.post(path + "/understanding/retry", json={})).status_code == 202
    assert (await api.post(path + "/understanding/retry", json={})).status_code == 409
    assert understand_next(app, uid)
    assert (await api.get(path + "/understanding")).json()["status"] == "completed"
    assert (await api.delete(path)).status_code == 204


@pytest.mark.postgres
@pytest.mark.anyio
async def test_transient_read_failure(workspace, monkeypatch):
    from app.workers import extraction

    app, api = workspace
    result = await send(api, "recover.pdf", sample("pdf"))
    uid = UUID(result.json()["id"])
    parse = extraction.parse
    attempts = []

    def temporary_lock(*args):
        attempts.append(1)
        if len(attempts) == 1:
            raise PermissionError
        return parse(*args)

    monkeypatch.setattr(extraction, "parse", temporary_lock)
    assert process_next(app, Event(), uid)
    assert len(attempts) == 2
    assert understand_next(app, uid)
    path = BASE + "/" + str(uid)
    assert (await api.get(path + "/extraction")).json()["pages"][0][
        "content"
    ] == "DocuMind test"
    assert (await api.delete(path)).status_code == 204


def test_span_evaluation():
    from app.ml.evaluate_ner import evaluate

    rows = [
        json.loads(line)
        for line in Path("tests/data/ner.jsonl").read_text(encoding="utf8").splitlines()
    ]
    result = evaluate(rows)
    assert result["tp"] + result["fn"] == 17
    assert result["tp"] > 0
    assert result["f1"] == pytest.approx(
        2
        * result["precision"]
        * result["recall"]
        / (result["precision"] + result["recall"])
    )
