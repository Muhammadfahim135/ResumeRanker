"""Stops oversized requests before they fill memory or the disk."""

from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings
from app.core.errors import Unauthorized
from app.core.security import decode_access_token

SMALL = 1024 * 1024  # forms and JSON
TOO_LARGE = "This request is too large."


class BodyLimit:
    """At most 1 MB, or a full batch of files on the upload address.

    A server reads a request before it knows who sent it. Uploads therefore need a valid access token
    before the first byte is accepted.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in ("POST", "PUT", "PATCH", "DELETE"):
            return await self.app(scope, receive, send)
        settings, headers, limit = get_settings(), Headers(scope=scope), SMALL
        if scope["method"] == "POST" and scope["path"].rstrip("/") == f"{settings.api_prefix}/resumes":
            scheme, _, token = headers.get("authorization", "").partition(" ")
            try:
                decode_access_token(token if scheme.lower() == "bearer" else "")
            except Unauthorized as exc:
                refusal = JSONResponse({"detail": exc.detail, "code": exc.code}, 401)
                return await refusal(scope, receive, send)
            # An administrator can allow single files of up to 50 MB in the platform settings.
            limit = max(settings.max_files_per_upload * settings.max_upload_bytes, 50 * SMALL) + SMALL
        declared = headers.get("content-length", "")
        if declared.isdigit() and int(declared) > limit:
            refusal = JSONResponse({"detail": TOO_LARGE, "code": "too_large"}, 413)
            return await refusal(scope, receive, send)
        received = 0

        async def counted() -> Message:  # the declared length can be missing
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise HTTPException(413, TOO_LARGE)
            return message

        await self.app(scope, counted, send)
