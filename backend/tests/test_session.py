"""The password for a deployed RepoMind."""
import pytest

from app.core import auth
from app.core.config import Settings, get_settings

PASSWORD = "correct-horse-battery"


@pytest.fixture
def locked(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "app_password", PASSWORD)
    auth._failures.clear()
    yield client
    auth._failures.clear()


def test_no_password_means_no_login(client):
    assert client.get("/api/session").json() == {"required": False, "signed_in": True}


def test_everything_needs_a_session(locked):
    paths = [("get", "/api/projects"), ("post", "/api/projects"), ("get", "/api/projects/x/chat"), ("get", "/docs"), ("get", "/openapi.json")]
    assert all(getattr(locked, method)(path).status_code == 401 for method, path in paths)
    assert locked.get("/api/live").json() == {"status": "ok"}


def test_public_health_tells_no_details(locked, ollama):
    ollama.mode = "missing"
    public = locked.get("/api/health").json()
    assert public["status"] == "ok" and public["model_ready"] is False and public["model"] is None
    assert "ollama" not in public["model_problem"].lower()
    locked.post("/api/session", json={"password": PASSWORD})
    assert "ollama pull" in locked.get("/api/health").json()["model_problem"]


def test_sign_in_and_out(locked):
    assert locked.post("/api/session", json={"password": "wrong"}).status_code == 401
    r = locked.post("/api/session", json={"password": PASSWORD})
    cookie = r.headers["set-cookie"].lower()
    assert r.status_code == 204 and "httponly" in cookie and "samesite=strict" in cookie and PASSWORD not in cookie
    assert locked.get("/api/projects").status_code == 200
    locked.delete("/api/session")
    assert locked.get("/api/projects").status_code == 401


def test_changed_expired_and_forged_sessions_are_refused(locked, monkeypatch):
    good = auth.new_session()
    assert auth.valid_session(good)
    end, nonce, signature = good.split(".")
    for bad in (None, "", "x", "a.b.c", f"{int(end) + 99}.{nonce}.{signature}", f"{end}.{nonce}.é"):
        assert not auth.valid_session(bad)
    with monkeypatch.context() as later:
        later.setattr(auth.time, "time", lambda: int(end) + 1)
        assert not auth.valid_session(good)
    monkeypatch.setattr(get_settings(), "app_password", "another-password")
    assert not auth.valid_session(good)


def test_guessing_is_limited(locked):
    codes = [locked.post("/api/session", json={"password": f"guess{i}"}).status_code for i in range(12)]
    assert codes == [401] * 10 + [429] * 2
    assert locked.post("/api/session", json={"password": PASSWORD}).status_code == 429


def test_production_refuses_weak_settings():
    for password in ("", "short", "change-me-please"):
        with pytest.raises(ValueError, match="APP_PASSWORD"):
            Settings(_env_file=None, environment="production", app_password=password)
    assert Settings(_env_file=None, environment="production", app_password=PASSWORD)
