import secrets
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.main import create_app
from app.models import AuthSession, User
from app.services.auth import cookie_name, hasher

pytestmark = [pytest.mark.postgres, pytest.mark.anyio]
AUTH = "/api/v1/auth"
ORIGIN = "http://127.0.0.1:5173"
HEADERS = {"origin": ORIGIN, "x-documind-csrf": "1"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def form():
    password = secrets.token_urlsafe(24)
    return {
        "name": "अनिता Rao",
        "email": secrets.token_hex(8) + "@example.com",
        "password": password,
        "confirm_password": password,
    }


@pytest.fixture
def app(cluster):
    from pydantic import SecretStr

    return create_app(
        cluster.model_copy(update={"jwt_secret": SecretStr(secrets.token_urlsafe(48))})
    )


def browser(app):
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://127.0.0.1:5173" + AUTH + "/",
        headers=HEADERS,
    )


@pytest.fixture
async def client(app):
    async with app.router.lifespan_context(app), browser(app) as api:
        yield api


def login_data(form):
    return {k: form[k] for k in ("email", "password")}


async def test_registration_login_and_hash(app, client, form):
    assert (await client.get("me")).status_code == 401
    response = await client.post("register", json=form)
    assert response.status_code == 201
    assert response.json()["name"] == form["name"]
    assert set(response.json()) == {"name", "id", "email", "created_at", "expires_at"}
    assert "password" not in response.text and form["password"] not in response.text
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    with app.state.sessions() as db:
        user = db.scalar(select(User).where(User.email == form["email"]))
        assert user.password_hash.startswith("$argon2id$")
        assert hasher.verify(user.password_hash, form["password"])
    duplicate = await client.post(
        "register", json={**form, "email": form["email"].upper()}
    )
    assert (
        duplicate.status_code == 409 and duplicate.json()["code"] == "email_unavailable"
    )
    await client.post("logout", json={})
    wrong = await client.post(
        "login", json={**login_data(form), "password": secrets.token_urlsafe(24)}
    )
    unknown = await client.post(
        "login", json={**login_data(form), "email": "absent@example.com"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["detail"] == unknown.json()["detail"]
    good = await client.post(
        "login", json={**login_data(form), "email": " " + form["email"].upper() + " "}
    )
    assert good.status_code == 200
    assert (await client.get("me")).json()["id"] == response.json()["id"]


async def test_cookie_lifetime_and_revocation(app, client, form):
    await client.post("register", json=form)
    name = cookie_name(app.state.settings)
    original = client.cookies[name]
    key = app.state.settings.jwt_secret.get_secret_value()
    claims = jwt.decode(
        original, key, algorithms=["HS256"], audience="documind-browser"
    )
    claims["exp"] = datetime.now(UTC) - timedelta(seconds=30)
    expired = jwt.encode(claims, key, algorithm="HS256")
    async with browser(app) as second:
        for value in [expired, original + "invalid", "malformed"]:
            second.cookies.set(name, value)
            assert (await second.get("me")).status_code == 401
        second.cookies.set(name, original)
        assert (await second.get("me")).status_code == 200
        assert (await client.post("logout", json={})).status_code == 204
        assert name not in client.cookies
        assert (await second.get("me")).status_code == 401
        assert (await client.post("logout", json={})).status_code == 204


async def test_profile_isolation_and_credential_rotation(app, client, form):
    first = (await client.post("register", json=form)).json()
    async with browser(app) as other, browser(app) as same:
        second = (
            await other.post(
                "register",
                json={**form, "email": secrets.token_hex(6) + "@example.com"},
            )
        ).json()
        await same.post("login", json=login_data(form))
        change = {
            "name": "New Name",
            "email": form["email"],
            "current_password": form["password"],
        }
        assert (
            await client.patch("me", json={**change, "id": second["id"]})
        ).status_code == 422
        assert (
            await client.patch("me", json={**change, "email": second["email"]})
        ).status_code == 409
        assert (
            await client.patch("me", json={**change, "current_password": "bad"})
        ).status_code == 403
        assert (await client.patch("me", json=change)).json()["id"] == first["id"]
        assert (await client.get("me")).json()["name"] == "New Name"
        assert (await other.get("me")).json() == second
        new = secrets.token_urlsafe(24)
        payload = {
            "current_password": form["password"],
            "password": new,
            "confirm_password": new,
        }
        assert (
            await client.post("password", json={**payload, "current_password": "bad"})
        ).status_code == 403
        assert (await client.post("password", json=payload)).status_code == 200
        assert (await same.get("me")).status_code == 401
        assert (await same.post("login", json=login_data(form))).status_code == 401
        assert (
            await same.post("login", json={"email": form["email"], "password": new})
        ).status_code == 200
        change.update(current_password=new, email=secrets.token_hex(8) + "@example.com")
        assert (await client.patch("me", json=change)).json()["email"] == change[
            "email"
        ]
        assert (await same.get("me")).status_code == 401
        assert (await other.get("me")).json() == second


async def test_csrf_and_cors(client, form):
    client.headers.clear()
    for headers in [
        {},
        {"origin": ORIGIN},
        {"x-documind-csrf": "1"},
        {**HEADERS, "origin": "https://untrusted.invalid"},
    ]:
        assert (
            await client.post("register", json=form, headers=headers)
        ).status_code == 403
    preflight = await client.options(
        "me",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "Content-Type, X-DocuMind-CSRF",
        },
    )
    assert preflight.status_code == 204
    assert preflight.headers["access-control-allow-credentials"] == "true"
    assert preflight.headers["access-control-allow-origin"] == ORIGIN
    assert (
        await client.post("register", headers=HEADERS, json=form)
    ).status_code == 201
    assert (await client.post("logout", json={})).status_code == 403
    assert (await client.get("me")).status_code == 200


async def test_invalid_input(client, form):
    for fields in [
        {"name": "   "},
        {"name": "a\nb"},
        {"email": "bad@"},
        {"email": "A <a@example.com>"},
        {"password": "short", "confirm_password": "short"},
        {"confirm_password": "mismatch value"},
        {"is_active": True},
        {"password": None},
    ]:
        response = await client.post("register", json={**form, **fields})
        assert response.status_code == 422
        assert form["password"] not in response.text


async def test_auth_throttle(cluster, form):
    app = create_app(cluster.model_copy(update={"auth_per_minute": 1}))
    async with browser(app) as api:
        assert (await api.post("register", json={})).status_code == 422
        limited = await api.post("login", json=login_data(form))
        assert limited.status_code == 429 and int(limited.headers["retry-after"]) > 0


async def test_disabled_user_and_session_expiry(app, client, form):
    await client.post("register", json=form)
    with app.state.sessions.begin() as db:
        user = db.scalar(select(User).where(User.email == form["email"]))
        session = user.sessions[0]
        db.delete(session)
        db.flush()
        db.add(
            AuthSession(
                id=session.id,
                user_id=user.id,
                expires_at=datetime.now(UTC) - timedelta(minutes=1),
            )
        )
    assert (await client.get("me")).status_code == 401
    assert (await client.post("login", json=login_data(form))).status_code == 200
    with app.state.sessions.begin() as db:
        user = db.scalar(select(User).where(User.email == form["email"]))
        user.is_active = False
    assert (await client.get("me")).status_code == 401
    assert (await client.post("login", json=login_data(form))).status_code == 401


async def test_normalized_account_throttle(client, form):
    for _ in range(6):
        assert (await client.post("login", json=login_data(form))).status_code == 401
    response = await client.post(
        "login", json={**login_data(form), "email": form["email"].upper()}
    )
    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0


async def test_concurrent_registration(app, form):
    import asyncio

    async with (
        app.router.lifespan_context(app),
        browser(app) as first,
        browser(app) as second,
    ):
        responses = await asyncio.gather(
            first.post("register", json=form), second.post("register", json=form)
        )
        assert sorted(response.status_code for response in responses) == [201, 409]


async def test_production_cookie(app, form):
    prod = create_app(
        app.state.settings.model_copy(
            update={
                "environment": "production",
                "allowed_origins": ("https://localhost",),
            }
        )
    )
    async with (
        prod.router.lifespan_context(prod),
        AsyncClient(
            transport=ASGITransport(app=prod), base_url="https://localhost"
        ) as api,
    ):
        response = await api.post(
            AUTH + "/register",
            json=form,
            headers={**HEADERS, "origin": "https://localhost"},
        )
        assert response.status_code == 201
        assert "__Host-documind" in response.headers["set-cookie"]
        assert "Secure" in response.headers["set-cookie"]
        assert (await api.get(AUTH + "/me")).status_code == 200
