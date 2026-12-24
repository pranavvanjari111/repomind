"""Serves the built React interface, so that one address holds both the interface and the API."""
import logging
import mimetypes
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings

log = logging.getLogger(__name__)
DIST = Path(__file__).resolve().parents[3] / "frontend" / "dist"
mimetypes.add_type("text/javascript", ".js")          # Windows can be set up to call it plain text

# Inline styles are needed by the diagrams. Scripts may only come from this site.
PAGE_HEADERS = {
    "Cache-Control": "no-cache",
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; object-src 'none'; "
                               "base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    "Referrer-Policy": "same-origin",
    "X-Frame-Options": "DENY",
}


class _Assets(StaticFiles):
    """Vite puts a hash in each file name, so a file never changes under the same name."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def add_frontend(app: FastAPI) -> None:
    """Call this after every API route is registered: the last route here answers all remaining paths."""
    index = DIST / "index.html"
    if not index.is_file():
        # Normal during development, where Vite serves the interface on its own port.
        level = logging.WARNING if get_settings().environment == "production" else logging.INFO
        log.log(level, "No built interface at %s, so only the API is served", DIST)
        return

    app.mount("/assets", _Assets(directory=DIST / "assets", check_dir=False), name="assets")
    public_files = {f.name: f for f in DIST.iterdir() if f.is_file() and f != index}      # favicon.svg

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def interface(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Not Found")      # a wrong API address must never look like a page
        if path in public_files:
            return FileResponse(public_files[path], headers=PAGE_HEADERS)
        if "." in path.rsplit("/", 1)[-1]:
            raise HTTPException(404, "Not Found")      # a missing file, not a page
        return FileResponse(index, headers=PAGE_HEADERS)      # React Router shows the right page
