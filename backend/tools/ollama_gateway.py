"""Lets a RepoMind on the internet use the Ollama on this computer, but only with a secret key.

    python -m tools.ollama_gateway            (run it in the backend folder)

Ollama itself has no login, so it must never be opened to the internet. Point the tunnel at this gateway instead. It
passes on the two requests RepoMind needs, listing models and chatting, and refuses everything else, so nobody can
download or delete models through it.
"""
import asyncio
import hmac
import json
import os
import secrets
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

OLLAMA = os.environ.get("OLLAMA_LOCAL_URL", "http://127.0.0.1:11434").rstrip("/")
PORT = int(os.environ.get("GATEWAY_PORT", "11500"))
KEY_FILE = Path(__file__).resolve().parents[1] / "data" / "gateway.key"
MAX_BODY = 2_000_000
KEEP_ALIVE = 10          # seconds between empty lines while the model is silent, so the tunnel does not hang up


def load_key() -> str:
    if not KEY_FILE.exists():
        KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
        KEY_FILE.write_text(secrets.token_urlsafe(32), encoding="utf-8")
    return KEY_FILE.read_text(encoding="utf-8").strip()


KEY = load_key()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def require_key(request: Request, call_next):
    given = request.headers.get("authorization", "")
    if not hmac.compare_digest(given.encode(), f"Bearer {KEY}".encode()):
        return JSONResponse({"error": "Wrong or missing key"}, status_code=401)
    return await call_next(request)


@app.get("/api/tags")
async def models():
    try:
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            reply = await client.get(f"{OLLAMA}/api/tags")
        return JSONResponse(reply.json(), status_code=reply.status_code)
    except (httpx.HTTPError, ValueError):
        return JSONResponse({"error": "Ollama is not running on this computer"}, status_code=503)


@app.post("/api/chat")
async def chat(request: Request):
    body = b""
    async for part in request.stream():
        body += part
        if len(body) > MAX_BODY:
            return JSONResponse({"error": "Request too large"}, status_code=413)
    try:
        payload = {**json.loads(body), "stream": True}
    except (ValueError, TypeError):
        return JSONResponse({"error": "Invalid request"}, status_code=400)
    return StreamingResponse(_relay(payload), media_type="application/x-ndjson")


async def _relay(payload: dict):
    """Pass on Ollama's lines as they come. When the reader leaves, the request to Ollama is closed, which stops the model."""
    lines: asyncio.Queue = asyncio.Queue()

    async def read() -> None:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(None, connect=5), trust_env=False) as client, \
                    client.stream("POST", f"{OLLAMA}/api/chat", json=payload) as reply:
                if reply.status_code != 200:
                    await lines.put(json.dumps({"error": f"Ollama answered with HTTP {reply.status_code}", "status": reply.status_code}))
                    return
                async for line in reply.aiter_lines():
                    if line:
                        await lines.put(line)
        except httpx.HTTPError:
            await lines.put(json.dumps({"error": "The connection to Ollama was lost", "status": 503}))
        finally:
            lines.put_nowait(None)

    reader = asyncio.create_task(read())
    try:
        while True:
            try:
                line = await asyncio.wait_for(lines.get(), KEEP_ALIVE)
            except asyncio.TimeoutError:
                yield "\n"
                continue
            if line is None:
                return
            yield line + "\n"
    finally:
        reader.cancel()


if __name__ == "__main__":
    try:
        names = [m["name"] for m in httpx.get(f"{OLLAMA}/api/tags", timeout=5, trust_env=False).json()["models"]]
        state = f"Ollama is running. Models: {', '.join(names) or 'none'}"
    except (httpx.HTTPError, ValueError, KeyError):
        state = f"WARNING: Ollama does not answer at {OLLAMA}. Start Ollama."
    print(f"\n{state}\n\nSecret key (OLLAMA_API_KEY in Render, share it with nobody):\n\n    {KEY}\n\n"
          f"Now start the tunnel to http://127.0.0.1:{PORT} in another window. Press Ctrl+C to stop.\n", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
