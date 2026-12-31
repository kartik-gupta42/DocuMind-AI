from http import HTTPStatus

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException

from app.schemas.common import ApiError


def failure(request: Request, status: int, code: str, detail: str, headers=None):
    payload = ApiError(code=code, detail=detail, request_id=request.state.request_id)
    return JSONResponse(payload.model_dump(), status_code=status, headers=headers)


async def invalid_request(request: Request, exc: RequestValidationError):
    # Only emit messages we control. Input values and field names can be sensitive.
    if any(error["type"] == "json_invalid" for error in exc.errors()):
        return failure(request, 400, "invalid_json", "Malformed JSON.")
    if request.url.path == "/api/v1/text/stats":
        return failure(
            request,
            422,
            "invalid_text",
            "Send only text, a nonblank string of up to 20,000 characters.",
        )
    return failure(request, 422, "validation_error", "Invalid request.")


async def http_error(request: Request, exc: HTTPException):
    status = exc.status_code
    if status == 413 and exc.detail == "Storage quota exceeded":
        return failure(request, status, "quota_exceeded", "Storage quota exceeded.")
    try:
        reason = HTTPStatus(status).phrase
    except ValueError:
        reason = "Request failed"
    headers = {
        k: v
        for k, v in (exc.headers or {}).items()
        if k.lower() in {"allow", "www-authenticate", "retry-after"}
    }
    return failure(request, status, f"http_{status}", reason, headers)


async def database_error(request: Request, exc: SQLAlchemyError):
    if isinstance(exc, IntegrityError):
        if (
            getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
            == "uq_documents_owner_id_sha256"
        ):
            return failure(
                request,
                409,
                "duplicate_document",
                "This file is already in your library.",
            )
        if (
            getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
            == "uq_users_email"
        ):
            return failure(
                request, 409, "email_unavailable", "This email is unavailable."
            )
        return failure(
            request, 409, "data_conflict", "Data conflicts with an existing constraint."
        )
    return failure(request, 503, "database_unavailable", "Database is unavailable.")
