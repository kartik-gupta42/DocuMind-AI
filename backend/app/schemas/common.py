from typing import Literal

from pydantic import BaseModel


class Health(BaseModel):
    status: Literal["ok"] = "ok"


class ApiError(BaseModel):
    code: str
    detail: str
    request_id: str


ERROR_RESPONSES = {
    status: {"model": ApiError}
    for status in (400, 401, 403, 404, 405, 408, 409, 413, 415, 422, 429, 500, 503)
}
