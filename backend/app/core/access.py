"""Decides who may use the API. Written as plain ASGI so that streamed answers notice at once when the reader leaves."""
import re
from urllib.parse import urlsplit

from starlette.datastructures import MutableHeaders
from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse

from app.core import auth
from app.core.config import get_settings

LOCAL_ORIGIN = re.compile(r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$")
PUBLIC = {"/api/live", "/api/session", "/api/health"}          # reachable without signing in
DOCS = ("/docs", "/redoc", "/openapi.json")


def own_origin(origin: str) -> bool:
    """Whether a request comes from RepoMind's own pages."""
    if get_settings().environment != "production":
        return bool(LOCAL_ORIGIN.match(origin))
    try:
        return urlsplit(origin).hostname in get_settings().host_list
    except ValueError:
        return False


def is_api(path: str) -> bool:
    """The API and its documentation. Everything else is the interface, which holds no data and must load before sign-in."""
    return path == "/api" or path.startswith(("/api/", *DOCS))


class AccessMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def with_headers(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                if is_api(scope["path"]):
                    headers["Cache-Control"] = "no-store"
            await send(message)

        request, app = HTTPConnection(scope), self.app
        origin = request.headers.get("origin")
        # Another website open in the same browser must not be able to use this API.
        if origin and not own_origin(origin):
            app = JSONResponse({"detail": "Requests from other websites are not allowed"}, status_code=403)
        elif auth.required() and is_api(scope["path"]) and scope["path"] not in PUBLIC and not auth.valid_session(request.cookies.get(auth.COOKIE)):
            app = JSONResponse({"detail": "Sign in first"}, status_code=401)
        await app(scope, receive, with_headers)
