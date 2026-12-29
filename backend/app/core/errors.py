"""Application errors and the handlers that turn them into one JSON shape.

Every error response is `{"detail": str, "code": str, "fields"?: {field: message}}`.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException

logger = logging.getLogger("resumeranker")


class AppError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, detail: str, *, code: str | None = None, fields: dict | None = None):
        super().__init__(detail)
        self.detail = detail
        self.code = code or self.code
        self.fields = fields


class NotFound(AppError):
    status_code = 404
    code = "not_found"


class Unauthorized(AppError):
    status_code = 401
    code = "unauthorized"


class Forbidden(AppError):
    status_code = 403
    code = "forbidden"


class Conflict(AppError):
    status_code = 409
    code = "conflict"


class RateLimited(AppError):
    status_code = 429
    code = "rate_limited"


def _payload(detail: str, code: str, fields: dict | None = None) -> dict:
    body = {"detail": detail, "code": code}
    if fields:
        body["fields"] = fields
    return body


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        return JSONResponse(
            _payload(exc.detail, exc.code, exc.fields), exc.status_code, headers=headers
        )

    @app.exception_handler(HTTPException)
    async def _http_error(_: Request, exc: HTTPException):
        return JSONResponse(
            _payload(str(exc.detail), "http_error"), exc.status_code, headers=exc.headers
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError):
        fields = {}
        for err in exc.errors():
            location = ".".join(str(p) for p in err["loc"] if p not in ("body", "query", "path"))
            fields[location or "request"] = err["msg"].removeprefix("Value error, ")
        name, message = next(iter(fields.items()), ("request", "Invalid request"))
        label = name.split(".")[0].replace("_", " ")
        return JSONResponse(
            jsonable_encoder(_payload(f"Please check the {label}: {message}", "validation_error", fields)),
            422,
        )

    @app.exception_handler(IntegrityError)
    async def _integrity_error(_: Request, exc: IntegrityError):
        # The full message can contain personal data, such as an email address.
        constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        logger.warning("Integrity error on %s", constraint)
        return JSONResponse(
            _payload("This conflicts with an existing record.", "conflict"), 409
        )

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            _payload("Something went wrong on our side. Please try again.", "server_error"), 500
        )
