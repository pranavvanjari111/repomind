"""One shared password for a deployed RepoMind. Signed-in browsers hold a signed cookie; nothing is stored per session."""
import hashlib
import hmac
import os
import secrets
import threading
import time
from collections import defaultdict
from pathlib import Path

from app.core.config import get_settings

COOKIE = "repomind_session"
MAX_FAILURES, WINDOW = 10, 15 * 60          # wrong passwords per address, and for how long they count

_failures: dict[str, list[float]] = defaultdict(list)
_lock = threading.Lock()


def required() -> bool:
    return bool(get_settings().app_password)


def _signature(text: str) -> str:
    path = Path(get_settings().data_dir) / "session.key"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    # The password is part of the signature, so changing it signs everyone out.
    return hmac.new(path.read_bytes(), f"{text}|{get_settings().app_password}".encode(), hashlib.sha256).hexdigest()


def new_session() -> str:
    text = f"{int(time.time()) + get_settings().session_days * 86400}.{secrets.token_hex(8)}"
    return f"{text}.{_signature(text)}"


def valid_session(cookie: str | None) -> bool:
    text, _, signature = (cookie or "").rpartition(".")
    if not text or not hmac.compare_digest(signature.encode(), _signature(text).encode()):
        return False
    return int(text.split(".")[0]) > time.time()


def check_password(password: str, address: str) -> str | None:
    """Returns an error message, or None when the password is right."""
    now = time.monotonic()
    with _lock:
        for key in [k for k, v in _failures.items() if v[-1] < now - WINDOW]:
            del _failures[key]
        recent = [t for t in _failures.get(address, []) if t > now - WINDOW]
        if len(recent) >= MAX_FAILURES:
            return "Too many wrong passwords. Try again in 15 minutes."
        if hmac.compare_digest(password.encode(), get_settings().app_password.encode()):
            _failures.pop(address, None)
            return None
        _failures[address] = [*recent, now]
        return "That password is not correct."
