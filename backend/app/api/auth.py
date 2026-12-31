from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.models import AuthSession, User
from app.schemas.auth import Login, PasswordChange, Profile, ProfileUpdate, Register
from app.services.auth import (
    cookie_name,
    credentials,
    hash_password,
    hasher,
    issue,
    profile,
    valid_password,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
Database = Annotated[Session, Depends(get_session, scope="function")]


def current_session(request: Request, db: Database) -> tuple[User, AuthSession]:
    ids = credentials(request)
    if ids:
        query = (
            select(User, AuthSession)
            .join(AuthSession)
            .where(
                User.id == ids[0],
                User.is_active,
                AuthSession.id == ids[1],
                AuthSession.expires_at > func.now(),
            )
        )
        if request.method != "GET" and request.url.path != "/api/v1/search":
            query = query.with_for_update(of=User)
        result = db.execute(query).one_or_none()
        if result:
            return result[0], result[1]
    raise HTTPException(401)


Identity = Annotated[
    tuple[User, AuthSession], Depends(current_session, scope="function")
]


def current_user(identity: Identity) -> User:
    """Use as a function-scoped dependency for owner-filtered routes."""
    return identity[0]


@router.post("/register", status_code=201)
def register(
    body: Register, db: Database, request: Request, response: Response
) -> Profile:
    user = User(
        email=body.email,
        display_name=body.name,
        password_hash=hash_password(body.password.get_secret_value()),
    )
    db.add(user)
    # The unique email constraint also covers concurrent registration.
    db.flush()
    return issue(db, user, request, response)


async def throttle_login(body: Login, request: Request) -> Login:
    _, retry = request.app.state.login_attempts.admit(body.email)
    if retry:
        raise HTTPException(429, headers={"Retry-After": str(retry)})
    return body


@router.post("/login")
def login(
    body: Annotated[Login, Depends(throttle_login)],
    db: Database,
    request: Request,
    response: Response,
) -> Profile:
    user = db.scalar(select(User).where(User.email == body.email).with_for_update())
    password = body.password.get_secret_value()
    if not valid_password(user, password):
        raise HTTPException(401)
    if hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    return issue(db, user, request, response, remember=body.remember)


@router.get("/session")
def session_status(request: Request, db: Database) -> Profile | None:
    """Guest-aware bootstrap. Keep /me protected."""
    try:
        return profile(*current_session(request, db))
    except HTTPException as exc:
        if exc.status_code == 401:
            return None
        raise


@router.get("/me")
def me(identity: Identity) -> Profile:
    return profile(*identity)


def revoke_all(db: Session, user: User):
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))


@router.patch("/me")
def update(
    body: ProfileUpdate,
    identity: Identity,
    db: Database,
    request: Request,
    response: Response,
) -> Profile:
    user, session = identity
    if not valid_password(user, body.current_password.get_secret_value()):
        raise HTTPException(403)
    user.display_name = body.name
    if user.email != body.email:
        user.email = body.email
        revoke_all(db, user)
        return issue(db, user, request, response)
    return profile(user, session)


@router.post("/password")
def change_password(
    body: PasswordChange,
    identity: Identity,
    db: Database,
    request: Request,
    response: Response,
) -> Profile:
    user, _ = identity
    if not valid_password(user, body.current_password.get_secret_value()):
        raise HTTPException(403)
    user.password_hash = hash_password(body.password.get_secret_value())
    revoke_all(db, user)
    return issue(db, user, request, response)


@router.post("/logout", status_code=204)
def logout(request: Request, db: Database) -> Response:
    ids = credentials(request)
    if ids:
        db.execute(
            delete(AuthSession).where(
                AuthSession.id == ids[1], AuthSession.user_id == ids[0]
            )
        )
    settings = request.app.state.settings
    response = Response(status_code=204)
    response.delete_cookie(
        cookie_name(settings),
        path="/",
        secure=settings.environment == "production",
        httponly=True,
        samesite="strict",
    )
    return response
