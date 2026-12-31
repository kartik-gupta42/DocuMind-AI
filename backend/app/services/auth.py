import secrets
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from threading import BoundedSemaphore
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException, Request, Response
from sqlalchemy import delete, func
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import AuthSession, User
from app.schemas.auth import Profile

hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
_hash_slots = BoundedSemaphore(4)
ISSUER = "documind-api"
AUDIENCE = "documind-browser"


@lru_cache(maxsize=1)
def dummy_hash():
    return hasher.hash(secrets.token_urlsafe(36))


def hash_password(password: str) -> str:
    # Each Argon2 operation reserves 64 MiB. Bound aggregate memory per worker.
    with _hash_slots:
        return hasher.hash(password)


def valid_password(user: User | None, password: str) -> bool:
    try:
        with _hash_slots:
            valid = hasher.verify(
                user.password_hash if user else dummy_hash(), password
            )
    except (InvalidHashError, VerificationError):
        return False
    return bool(valid and user and user.is_active)


def key(settings: Settings) -> str:
    if not settings.jwt_secret:
        raise HTTPException(503)
    return settings.jwt_secret.get_secret_value()


def cookie_name(settings: Settings) -> str:
    return (
        "__Host-documind" if settings.environment == "production" else "documind_access"
    )


def credentials(request: Request) -> tuple[UUID, UUID] | None:
    settings = request.app.state.settings
    raw = request.cookies.get(cookie_name(settings))
    if not raw or len(raw) > 4096:
        return None
    try:
        data = jwt.decode(
            raw,
            key(settings),
            algorithms=["HS256"],
            issuer=ISSUER,
            audience=AUDIENCE,
            options={"require": ["exp", "iat", "jti", "sub", "iss", "aud"]},
        )
        return UUID(data["sub"]), UUID(data["jti"])
    except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError):
        return None


def profile(user: User, session: AuthSession) -> Profile:
    return Profile(
        id=user.id,
        name=user.display_name,
        email=user.email,
        created_at=user.created_at.astimezone(UTC),
        expires_at=session.expires_at.astimezone(UTC),
    )


def issue(
    db: Session, user: User, request: Request, response: Response, *, remember=True
) -> Profile:
    settings = request.app.state.settings
    now = datetime.now(UTC).replace(microsecond=0)
    expires = now + timedelta(minutes=settings.access_minutes)
    db.execute(delete(AuthSession).where(AuthSession.expires_at <= func.now()))
    previous = credentials(request)
    if previous:
        db.execute(
            delete(AuthSession).where(
                AuthSession.id == previous[1], AuthSession.user_id == previous[0]
            )
        )
    session = AuthSession(user_id=user.id, expires_at=expires)
    db.add(session)
    db.flush()
    token = jwt.encode(
        {
            "sub": str(user.id),
            "jti": str(session.id),
            "iat": now,
            "exp": expires,
            "iss": ISSUER,
            "aud": AUDIENCE,
        },
        key(settings),
        algorithm="HS256",
    )
    response.set_cookie(
        cookie_name(settings),
        token,
        max_age=settings.access_minutes * 60 if remember else None,
        secure=settings.environment == "production",
        httponly=True,
        samesite="strict",
        path="/",
    )
    return profile(user, session)
