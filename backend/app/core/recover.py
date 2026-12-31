"""Offline account recovery for the trusted local database operator."""

from getpass import getpass

from sqlalchemy import select

from app.api.auth import revoke_all
from app.models import User
from app.schemas.auth import NewPassword
from app.services.audit import record
from app.services.auth import hash_password


def reset(db, email, values):
    user = db.scalar(
        select(User).where(User.email == email.strip().lower()).with_for_update()
    )
    if not user or not user.is_active:
        raise ValueError("Account unavailable")
    user.password_hash = hash_password(values.password.get_secret_value())
    revoke_all(db, user)
    record(db, user.id, "Password recovered", user.id, "user")


if __name__ == "__main__":
    from app.main import app

    email = input("Account email > ")
    try:
        values = NewPassword(
            password=getpass("New password > "), confirm_password=getpass("Repeat > ")
        )
        with app.state.sessions.begin() as db:
            reset(db, email, values)
    except ValueError:
        raise SystemExit(
            "Check email, status and matching passwords (12 to 128 characters)."
        ) from None
    print("Password updated. Previous sessions revoked.")
