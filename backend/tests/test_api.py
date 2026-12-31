import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client():
    app = create_app(Settings(_env_file=None))
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://localhost"
    ) as api:
        yield api


async def test_health(client):
    assert (await client.get("/api/v1/health")).json() == {"status": "ok"}


async def test_bilingual_text(client):
    text = "Hello world\r\nनमस्ते\r\n \r\nदुनिया 🌍"
    response = await client.post("/api/v1/text/stats", json={"text": text})
    assert response.status_code == 200
    assert response.json() == {"words": 5, "characters": len(text), "paragraphs": 2}


@pytest.mark.parametrize("value", ["", " \n ", 42, None, "sensitive" * 2500])
async def test_invalid_input(client, value):
    response = await client.post("/api/v1/text/stats", json={"text": value})
    assert response.status_code == 422
    assert "sensitive" not in response.text


async def test_limit(client):
    result = await client.post("/api/v1/text/stats", json={"text": "a" * 20000})
    assert result.json()["characters"] == 20000
