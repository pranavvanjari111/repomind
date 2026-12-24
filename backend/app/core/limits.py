"""Caps request bodies by counting the bytes actually received, so a missing Content-Length cannot bypass the limit."""
from starlette.responses import JSONResponse

from app.core.config import get_settings

MAX_BODY = 1_000_000                # ordinary JSON requests
UPLOAD_PATH = "/api/projects"


class _TooLarge(Exception):
    pass


class BodyLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if scope["path"] == UPLOAD_PATH:
            limit = get_settings().max_upload_size_mb * 1024 * 1024 + 64 * 1024   # room for multipart framing
        else:
            limit = MAX_BODY
        declared = dict(scope["headers"]).get(b"content-length", b"")
        too_large = JSONResponse({"detail": "Request too large"}, status_code=413)
        if declared.isdigit() and int(declared) > limit:
            return await too_large(scope, receive, send)
        received, started, over = 0, False, False

        async def counted():
            nonlocal received, over
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                over = True
                raise _TooLarge()
            return message

        async def tracked(message):
            nonlocal started
            if over and not started:   # the framework turned our error into its own reply; replace it with a 413
                return
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, counted, tracked)
        except _TooLarge:
            pass
        if over and not started:
            await too_large(scope, receive, send)
