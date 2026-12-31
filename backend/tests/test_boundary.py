import json
import logging
import secrets
from uuid import UUID

import anyio
import pytest
from httpx import ASGITransport, AsyncClient

from app.api.dependencies import get_text_processor
from app.core.config import Settings
from app.main import create_app

pytestmark = pytest.mark.anyio
STATS = "/api/v1/text/stats"
HEALTH = "/api/v1/health"
ORIGIN = "http://127.0.0.1:5173"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def client(app=None, peer="127.0.0.1", **settings):
    app = app or create_app(Settings(_env_file=None, **settings))
    return AsyncClient(
        transport=ASGITransport(app=app, client=(peer, 1000)),
        base_url="http://localhost",
    )


def check_error(response, status, code):
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"code", "detail", "request_id"}
    assert body["code"] == code
    assert UUID(body["request_id"]).version == 4
    assert body["request_id"] == response.headers["x-request-id"]
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"


async def test_preflight_and_allowed_response():
    async with client() as api:
        preflight = await api.options(
            STATS,
            headers={
                "Origin": ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type, Authorization",
            },
        )
        assert preflight.status_code == 204
        assert preflight.headers["access-control-allow-origin"] == ORIGIN
        assert "POST" in preflight.headers["access-control-allow-methods"]
        assert "access-control-allow-credentials" not in preflight.headers
        response = await api.post(
            STATS, json={"text": "ok"}, headers={"Origin": ORIGIN}
        )
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == ORIGIN
        assert "Origin" in response.headers["vary"]
        assert response.headers["x-frame-options"] == "DENY"
        assert "default-src 'none'" in response.headers["content-security-policy"]


@pytest.mark.parametrize(
    "origin", ["null", "https://unlisted.invalid", ORIGIN + ".example"]
)
async def test_unknown_origin(origin):
    async with client() as api:
        response = await api.post(
            STATS, json={"text": "ok"}, headers={"Origin": origin}
        )
        check_error(response, 403, "origin_denied")
        assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize(
    "method,header", [("DELETE", "authorization"), ("POST", "x-extra")]
)
async def test_preflight_restrictions(method, header):
    async with client() as api:
        response = await api.options(
            STATS,
            headers={
                "Origin": ORIGIN,
                "Access-Control-Request-Method": method,
                "Access-Control-Request-Headers": header,
            },
        )
        check_error(response, 403, "preflight_denied")


@pytest.mark.parametrize(
    "host", ["localhost.bad", "localhost:x", "localhost:8000:80", "localhost:0"]
)
async def test_host(host):
    async with client() as api:
        check_error(await api.get(HEALTH, headers={"host": host}), 400, "invalid_host")


@pytest.mark.parametrize(
    "payload,code,status",
    [
        (b'{"text":', "invalid_json", 400),
        (b'{"text":"\\ud800"}', "invalid_text", 422),
        (b'{"text":"a\\u0000b"}', "invalid_text", 422),
        (b'{"text":"ok","unwanted":"sensitive"}', "invalid_text", 422),
        (b"{}", "invalid_text", 422),
        (b"[]", "invalid_text", 422),
        (b'{"text":false}', "invalid_text", 422),
    ],
)
async def test_validation(payload, code, status):
    async with client() as api:
        response = await api.post(
            STATS, content=payload, headers={"content-type": "application/json"}
        )
        check_error(response, status, code)
        assert "sensitive" not in response.text


async def test_http_errors_and_schema():
    async with client() as api:
        check_error(await api.get("/missing"), 404, "http_404")
        response = await api.get(STATS)
        check_error(response, 405, "http_405")
        assert response.headers["allow"] == "POST"
        schema = (await api.get("/api/openapi.json")).json()
        responses = schema["paths"][STATS]["post"]["responses"]
        for status in ("400", "415", "422", "429", "500"):
            assert responses[status]["content"]["application/json"]["schema"][
                "$ref"
            ].endswith("/ApiError")
        assert (await api.get("/api/docs")).status_code == 200


async def test_no_production_docs():
    async with client(
        environment="production",
        allowed_origins=["https://docs.example"],
        jwt_secret=secrets.token_urlsafe(48),
    ) as api:
        for path in ("/api/docs", "/api/openapi.json", "/docs/oauth2-redirect"):
            check_error(await api.get(path), 404, "http_404")
        assert (await api.get(HEALTH)).status_code == 200


async def test_byte_limit():
    body = '{"text":"हिंदी"}'.encode()
    async with client(max_body_bytes=len(body)) as api:
        headers = {"content-type": "application/json; charset=utf-8"}
        assert (await api.post(STATS, content=body, headers=headers)).status_code == 200
        check_error(
            await api.post(STATS, content=body + b" ", headers=headers),
            413,
            "body_too_large",
        )

        async def chunks():
            yield body[:4]
            yield body[4:]
            yield b" "

        check_error(
            await api.post(STATS, content=chunks(), headers=headers),
            413,
            "body_too_large",
        )


async def test_timeout():
    async def delayed():
        yield b"{"
        await anyio.sleep(1)
        yield b"}"

    async with client(body_timeout_seconds=0.1) as api:
        response = await api.post(
            STATS, content=delayed(), headers={"content-type": "application/json"}
        )
        check_error(response, 408, "body_timeout")


async def test_headers_and_encoding():
    async with client() as api:
        check_error(await api.post(STATS, content="text"), 415, "json_required")
        check_error(
            await api.post(STATS, json={}, headers={"Content-Encoding": "gzip"}),
            415,
            "encoding_denied",
        )
        for length in ("-1", "x", "20"):
            response = await api.post(
                STATS, json={}, headers={"content-length": length}
            )
            check_error(response, 400, "invalid_length")


async def test_budgets_and_peers():
    app = create_app(
        Settings(_env_file=None, requests_per_minute=2, health_per_minute=1)
    )
    async with client(app) as api:
        first = await api.post(STATS, json={"text": "hi"})
        assert first.headers["x-ratelimit-remaining"] == "1"
        check_error(await api.post(STATS, json={}), 422, "invalid_text")
        blocked = await api.post(
            STATS, json={}, headers={"Origin": ORIGIN, "X-Forwarded-For": "192.0.2.10"}
        )
        check_error(blocked, 429, "rate_limited")
        assert 0 < int(blocked.headers["retry-after"]) <= 30
        assert blocked.headers["access-control-allow-origin"] == ORIGIN
        assert (await api.get(HEALTH)).status_code == 200
        check_error(await api.get(HEALTH), 429, "rate_limited")
    async with client(app, peer="192.0.2.11") as other:
        assert (await other.post(STATS, json={"text": "hi"})).status_code == 200


async def test_logging_and_dependency_failure(caplog):
    def fail():
        raise RuntimeError("sensitive exception")

    caplog.set_level(logging.INFO, logger="documind.requests")
    app = create_app(Settings(_env_file=None))
    app.dependency_overrides[get_text_processor] = fail
    async with client(app) as api:
        response = await api.post(
            STATS + "?q=sensitive",
            headers={
                "Origin": ORIGIN,
                "Authorization": "Bearer sensitive",
                "X-Request-ID": "sensitive",
            },
            json={"text": "sensitive document"},
        )
        check_error(response, 500, "internal_error")
        assert response.headers["access-control-allow-origin"] == ORIGIN
        assert "sensitive" not in response.text
        app.dependency_overrides.clear()
        await api.get("/sensitive")
        invalid = await api.post(STATS, json={"sensitive": "sensitive"})
        check_error(invalid, 422, "invalid_text")
    logs = [r.message for r in caplog.records if r.name == "documind.requests"]
    assert len(logs) == 3
    assert "sensitive" not in "".join(logs)
    event = json.loads(logs[0])
    assert event["status"] == 500
    assert event["error_type"] == "RuntimeError"
    assert event["request_id"] == response.headers["x-request-id"]
    assert event["route"] == STATS


async def test_concurrent_requests_share_quota():
    statuses = []
    async with client(requests_per_minute=3) as api:

        async def call():
            statuses.append((await api.post(STATS, json={"text": "hello"})).status_code)

        async with anyio.create_task_group() as group:
            for _ in range(10):
                group.start_soon(call)
    assert statuses.count(200) == 3
    assert statuses.count(429) == 7


async def test_max_unicode_payload():
    async with client() as api:
        data = json.dumps({"text": "🌍" * 20000}, ensure_ascii=True)
        response = await api.post(
            STATS, content=data, headers={"content-type": "application/json"}
        )
        assert response.json()["characters"] == 20000
