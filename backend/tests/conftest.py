import io
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app
from tests.fake_ollama import FakeOllama

SAMPLES = Path(__file__).parent / "samples"


@pytest.fixture
def ollama():
    fake = FakeOllama()
    yield fake
    fake.close()


@pytest.fixture
def client(monkeypatch, tmp_path, ollama):
    s = get_settings()
    for key, value in dict(data_dir=str(tmp_path / "data"), ollama_base_url=ollama.url, llm_model=ollama.model, max_review_chunks=24, auto_suggestions=2).items():
        monkeypatch.setattr(s, key, value)
    with TestClient(app, base_url="http://localhost") as c:
        yield c


def make_zip(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return buf.getvalue()


def sample_zip(name: str) -> bytes:
    root = SAMPLES / name
    return make_zip({f"{name}/{p.relative_to(root).as_posix()}": p.read_bytes() for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts})


def upload(client, data: bytes, filename="demo.zip", **form):
    return client.post("/api/projects", data=form, files={"file": (filename, data, "application/zip")})


def wait(client, project_id: str, seconds: float = 30) -> dict:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        run = client.get(f"/api/projects/{project_id}/analysis").json()
        if run["status"] not in {"queued", "running"}:
            return run
        time.sleep(0.05)
    raise AssertionError(f"The analysis did not finish: {run}")


def analyse(client, data: bytes) -> tuple[str, dict]:
    r = upload(client, data)
    assert r.status_code == 201, r.text
    project_id = r.json()["id"]
    assert client.post(f"/api/projects/{project_id}/analysis").status_code == 202
    return project_id, wait(client, project_id)
