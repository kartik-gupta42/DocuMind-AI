"""Generate the development signing key once, without printing it."""

import os
import secrets

from app.core.config import AUTH_ENV

if __name__ == "__main__":
    AUTH_ENV.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with AUTH_ENV.open("x", encoding="ascii") as file:
        if os.name != "nt":
            os.fchmod(file.fileno(), 0o600)
        file.write("DOCUMIND_JWT_SECRET=" + secrets.token_urlsafe(48) + "\n")
    print("Local signing key generated outside the repository.")
