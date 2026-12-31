"""Shared request controls with a separate bounded multipart upload policy."""

import json
import logging
from time import perf_counter
from uuid import uuid4

from anyio import SpooledTemporaryFile, fail_after
from starlette.datastructures import MutableHeaders
from starlette.requests import ClientDisconnect, Request
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import API_PREFIX, Settings
from app.core.errors import failure
from app.core.limits import TokenBuckets

logger = logging.getLogger("documind.requests")
METHODS = {"GET", "POST", "OPTIONS", "PATCH", "DELETE"}
UPLOAD = API_PREFIX + "/documents/upload"
MULTIPART_OVERHEAD = 65536
CORS_HEADERS = {"accept", "content-type", "authorization"}
EXPOSED = "X-Request-ID, Retry-After, X-RateLimit-Limit, X-RateLimit-Remaining"


def route_label(scope: Scope) -> str:
    # Use only registered route templates, never client-supplied path segments.
    template = getattr(scope.get("route"), "path", None)
    if not template:
        return "unmatched"
    if scope["path"].startswith(API_PREFIX + "/") and not template.startswith(
        API_PREFIX + "/"
    ):
        return API_PREFIX + template
    return template


class ApiBoundary:
    def __init__(self, app: ASGIApp, settings: Settings):
        self.app = app
        self.settings = settings
        self.api = TokenBuckets(settings.requests_per_minute, settings.max_clients)
        self.health = TokenBuckets(settings.health_per_minute, settings.max_clients)
        self.auth = TokenBuckets(settings.auth_per_minute, settings.max_clients)

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        request = Request(scope, receive)
        request.state.request_id = uuid4().hex
        started = perf_counter()
        status = 500
        sent = False
        extra = {
            "X-Request-ID": request.state.request_id,
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
            "Cache-Control": "no-store",
        }
        if scope["path"] != "/api/docs":
            extra["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'"
            )

        async def secure_send(message: Message):
            nonlocal status, sent
            if message["type"] == "http.response.start":
                status, sent = message["status"], True
                headers = MutableHeaders(scope=message)
                headers.update(extra)
                headers.add_vary_header("Origin")
            await send(message)

        error_type = None
        try:
            response = self.check_headers(request, extra)
            if response is None:
                response = await self.forward(request, receive, secure_send)
            if response is not None:
                await response(scope, receive, secure_send)
        except ClientDisconnect:
            status = 499
        except Exception as exc:  # noqa: BLE001 - final sanitized boundary for unexpected failures
            # Never log exception text, which may include document data.
            error_type = type(exc).__name__
            if sent:
                raise RuntimeError("Response interrupted") from None
            response = failure(request, 500, "internal_error", "Internal server error.")
            await response(scope, receive, secure_send)
        finally:
            level = (
                logging.ERROR
                if status >= 500
                else logging.WARNING
                if status >= 400
                else logging.INFO
            )
            if level >= getattr(logging, self.settings.log_level):
                logger.log(
                    level,
                    json.dumps(
                        {
                            "request_id": request.state.request_id,
                            "method": request.method
                            if request.method in METHODS
                            else "OTHER",
                            "route": route_label(scope),
                            "status": status,
                            "duration_ms": round((perf_counter() - started) * 1000, 2),
                            "error_type": error_type,
                        }
                    ),
                )

    def check_headers(self, request: Request, extra: dict[str, str]) -> Response | None:
        client = request.client.host if request.client else "unknown"
        health = (
            request.scope["path"] == API_PREFIX + "/health" and request.method == "GET"
        )
        budget = self.health if health else self.api
        path = request.scope["path"]
        auth = path.startswith(API_PREFIX + "/auth/")
        documents = path == API_PREFIX + "/documents" or path.startswith(
            API_PREFIX + "/documents/"
        )
        chat = path == API_PREFIX + "/conversations" or path.startswith(
            API_PREFIX + "/conversations/"
        )
        reports = path == API_PREFIX + "/reports" or path.startswith(
            API_PREFIX + "/reports/"
        )
        private = (
            path in {API_PREFIX + "/analytics", API_PREFIX + "/graph"}
            or path.startswith((API_PREFIX + "/admin/", API_PREFIX + "/graph/"))
            or reports
            or chat
            or auth
            or documents
            or path == API_PREFIX + "/search"
        )
        writing = private and request.method in {"POST", "PATCH", "PUT", "DELETE"}
        upload = path == UPLOAD and request.method == "POST"
        if auth and request.method == "GET":
            budget = self.health
        if auth and writing and path != API_PREFIX + "/auth/logout":
            budget = self.auth
        remaining, retry = budget.admit(client)
        extra["X-RateLimit-Limit"] = str(budget.capacity)
        extra["X-RateLimit-Remaining"] = str(remaining)

        headers = request.headers
        host, sep, port = headers.get("host", "").lower().partition(":")
        if (
            len(headers.getlist("host")) != 1
            or host not in self.settings.allowed_hosts
            or (
                sep
                and not (
                    port.isascii()
                    and port.isdigit()
                    and len(port) <= 5
                    and 0 < int(port) <= 65535
                )
            )
        ):
            return failure(request, 400, "invalid_host", "Invalid host.")

        origins = headers.getlist("origin")
        if origins:
            if len(origins) != 1 or origins[0] not in self.settings.allowed_origins:
                return failure(request, 403, "origin_denied", "Origin not allowed.")
            extra["Access-Control-Allow-Origin"] = origins[0]
            extra["Access-Control-Expose-Headers"] = EXPOSED
            if private:
                extra["Access-Control-Allow-Credentials"] = "true"

        if writing and (not origins or headers.getlist("x-documind-csrf") != ["1"]):
            return failure(
                request, 403, "csrf_denied", "Missing trusted origin or request header."
            )

        if retry:
            return failure(
                request,
                429,
                "rate_limited",
                "Too many requests.",
                {"Retry-After": str(retry)},
            )

        if request.method == "OPTIONS" and origins:
            methods = {"GET", "POST", "PATCH"} if auth else {"GET", "POST"}
            if documents or chat or reports or path.startswith(API_PREFIX + "/admin/"):
                methods = {"GET", "POST", "DELETE", "PATCH"}
            allowed = CORS_HEADERS | {"x-documind-csrf"} if private else CORS_HEADERS
            requested = {
                s.strip().lower()
                for s in headers.get("access-control-request-headers", "").split(",")
                if s.strip()
            }
            if (
                headers.get("access-control-request-method") not in methods
                or not requested <= allowed
            ):
                return failure(
                    request, 403, "preflight_denied", "Preflight not allowed."
                )
            extra.update(
                {
                    "Access-Control-Allow-Methods": ", ".join(sorted(methods)),
                    "Access-Control-Allow-Headers": ", ".join(sorted(allowed)),
                    "Access-Control-Max-Age": "600",
                }
            )
            return Response(status_code=204)

        lengths = headers.getlist("content-length")
        if lengths:
            value = lengths[0]
            if (
                len(lengths) != 1
                or "transfer-encoding" in headers
                or not value.isascii()
                or not value.isdigit()
                or len(value) > 19
            ):
                return failure(
                    request, 400, "invalid_length", "Invalid content length."
                )
            limit = (
                self.settings.max_upload_bytes + MULTIPART_OVERHEAD
                if upload
                else self.settings.max_body_bytes
            )
            if int(value) > limit:
                return failure(
                    request, 413, "body_too_large", "Request body is too large."
                )
        if headers.get("content-encoding", "identity").lower() != "identity":
            return failure(
                request, 415, "encoding_denied", "Send an uncompressed body."
            )
        if request.method in {"POST", "PATCH", "PUT"}:
            types = headers.getlist("content-type")
            if upload:
                if (
                    len(types) != 1
                    or types[0].partition(";")[0].lower().strip()
                    != "multipart/form-data"
                ):
                    return failure(
                        request, 415, "multipart_required", "Use multipart/form-data."
                    )
                return None
            if (
                len(types) != 1
                or types[0].split(";")[0].strip().lower() != "application/json"
            ):
                return failure(request, 415, "json_required", "Use application/json.")
        return None

    async def forward(
        self, request: Request, receive: Receive, send: Send
    ) -> Response | None:
        if request.scope["path"] == UPLOAD and request.method == "POST":
            return await self.forward_upload(request, receive, send)
        # Enforce the actual byte count even when Content-Length is absent or incorrect.
        body = bytearray()
        try:
            with fail_after(self.settings.body_timeout_seconds):
                async for chunk in request.stream():
                    if len(body) + len(chunk) > self.settings.max_body_bytes:
                        return failure(
                            request, 413, "body_too_large", "Request body is too large."
                        )
                    body.extend(chunk)
        except TimeoutError:
            return failure(request, 408, "body_timeout", "Request body timed out.")

        length = request.headers.get("content-length")
        if length is not None and int(length) != len(body):
            return failure(request, 400, "invalid_length", "Invalid content length.")
        delivered = False

        async def replay():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(request.scope, replay, send)
        return None

    async def forward_upload(
        self, request: Request, receive: Receive, send: Send
    ) -> Response | None:
        from app.services.auth import credentials

        if not credentials(request):
            return failure(
                request, 401, "authentication_required", "Log in to upload files."
            )
        # Cap the entire body before multipart parsing, including chunked requests.
        size = 0
        async with SpooledTemporaryFile(max_size=512 * 1024, mode="w+b") as spool:
            try:
                with fail_after(self.settings.upload_timeout_seconds):
                    async for chunk in request.stream():
                        size += len(chunk)
                        if size > self.settings.max_upload_bytes + MULTIPART_OVERHEAD:
                            return failure(
                                request, 413, "body_too_large", "Upload too large."
                            )
                        await spool.write(chunk)
            except TimeoutError:
                return failure(request, 408, "body_timeout", "Upload timed out.")
            if int(request.headers.get("content-length", size)) != size:
                return failure(
                    request, 400, "invalid_length", "Invalid content length."
                )
            await spool.seek(0)
            remaining = size

            async def replay():
                nonlocal remaining
                if remaining < 0:
                    return await receive()
                data = await spool.read(65536)
                remaining -= len(data)
                if remaining == 0:
                    remaining = -1
                return {
                    "type": "http.request",
                    "body": data,
                    "more_body": remaining > 0,
                }

            await self.app(request.scope, replay, send)
        return None
