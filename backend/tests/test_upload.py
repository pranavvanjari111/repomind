"""ZIP validation, safe extraction and the read-only file API."""
import io
import stat
import zipfile
from pathlib import Path

import pytest

from app.core.config import get_settings
from tests.conftest import make_zip, sample_zip, upload


def link_zip(path="link", extra=None) -> bytes:
    buf = io.BytesIO(make_zip(extra or {}))
    with zipfile.ZipFile(buf, "a") as zf:
        info = zipfile.ZipInfo(path)
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(info, "/etc/passwd")
    return buf.getvalue()


def corrupted_zip() -> bytes:
    raw = bytearray(make_zip({"a.py": "x = 1\n" * 500}))
    raw[40:60] = b"\xff" * 20
    return bytes(raw)


def stored(tmp_path) -> list[Path]:
    return [p for p in (tmp_path / "data").rglob("*") if p.is_file() and not p.name.startswith("repomind.db")]


@pytest.mark.parametrize("data,expect", [
    (b"not a zip at all", "valid ZIP"),
    (make_zip({}), "empty"),
    (make_zip({"../evil.py": "x"}), "traversal"),
    (make_zip({"a/../../evil.py": "x"}), "traversal"),
    (make_zip({"a.py": "x", "node_modules/../../evil.py": "x"}), "traversal"),
    (make_zip({"/etc/evil": "x"}), "unsafe path"),
    (make_zip({"C:/evil.py": "x"}), "unsafe path"),
    (make_zip({"..\\evil.py": "x"}), "traversal"),
    (make_zip({"a.py": "1", "A.py": "2"}), "duplicate"),
    (make_zip({"a": "1", "a/b.py": "2"}), "file and a folder"),
    (make_zip({f"b{i}.txt": "0" * 15_000_000 for i in range(2)}), "ZIP bomb"),
    (link_zip(), "empty"),
    (corrupted_zip(), "corrupted"),
])
def test_hostile_archives_leave_nothing_behind(client, tmp_path, data, expect):
    r = upload(client, data)
    assert r.status_code in (400, 413) and expect in r.json()["detail"], r.text
    assert client.get("/api/projects").json() == []
    assert stored(tmp_path) == [] and not list(tmp_path.rglob("evil*"))


def test_limits(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "max_archive_files", 2)
    assert upload(client, make_zip({f"f{i}": "x" for i in range(3)})).status_code == 413
    monkeypatch.setattr(s, "max_extracted_size_mb", 1)
    assert "expands to more than" in upload(client, make_zip({"big": "ab" * 700_000})).json()["detail"]
    monkeypatch.setattr(s, "max_upload_size_mb", 0)
    assert upload(client, make_zip({"a": "x"}) + b"0" * 100_000).status_code == 413
    assert upload(client, make_zip({"a": "x"}), "a.tar").status_code == 400


def test_dependency_folders_with_links_do_not_block_an_upload(client, tmp_path):
    files = {"app/main.py": "print(1)\n", "app/.git/config": "x", **{f"app/node_modules/p{i}/index.js": "x" for i in range(60)}}
    r = upload(client, link_zip("app/node_modules/.bin/tool", files))
    assert r.status_code == 201, r.text
    assert [p.name for p in stored(tmp_path)] == ["main.py"]


def test_oversized_files_and_links_are_skipped_not_fatal(client, monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "max_file_size_mb", 1)
    r = upload(client, link_zip("a/link", {"a/main.py": "x = 1\n", "a/video.bin": bytes(2_000_000)}))
    assert r.status_code == 201
    assert [p.name for p in stored(tmp_path)] == ["main.py"]


def test_secret_files_are_never_stored(client, tmp_path):
    pid = upload(client, sample_zip("mern_app")).json()["id"]
    assert not list((tmp_path / "data").rglob(".env"))
    assert b"SuperSecret99" not in b"".join(p.read_bytes() for p in (tmp_path / "data").rglob("*") if p.is_file())
    assert client.get(f"/api/projects/{pid}/file", params={"path": ".env"}).status_code == 404


def test_browsing_is_confined_to_the_project(client):
    pid = upload(client, sample_zip("python_cli"), name="Expenses").json()["id"]
    paths = {e["path"] for e in client.get(f"/api/projects/{pid}/tree").json()["entries"]}
    assert {"main.py", "expenses", "expenses/storage.py"} <= paths
    get = lambda path: client.get(f"/api/projects/{pid}/file", params={"path": path})      # noqa: E731
    assert "monthly_total" in get("main.py").json()["content"]
    for bad in ("../../repomind.db", "/etc/passwd", "a/../../../x", "..", "C:/x", "a\\b"):
        assert get(bad).status_code in (400, 404), bad
    assert client.get("/api/projects/..%2F..%2Fetc/tree").status_code == 404


def test_delete_removes_files_and_results(client, tmp_path):
    pid = upload(client, sample_zip("python_cli")).json()["id"]
    assert client.delete(f"/api/projects/{pid}").status_code == 204
    assert client.get(f"/api/projects/{pid}").status_code == 404 and stored(tmp_path) == []


def test_only_local_pages_may_use_the_api(client):
    assert client.get("/api/projects", headers={"Origin": "http://localhost:5173"}).status_code == 200
    assert client.get("/api/projects", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/api/projects", headers={"Host": "evil.example"}).status_code == 400


def test_there_is_no_way_to_change_a_project(client):
    """Read-only by design: no endpoint accepts file content or runs anything."""
    methods = {(m.upper(), path) for path, item in client.get("/openapi.json").json()["paths"].items() for m in item}
    writes = {(m, p) for m, p in methods if m != "GET"}
    assert writes == {("POST", "/api/projects"), ("DELETE", "/api/projects/{project_id}"), ("POST", "/api/projects/{project_id}/analysis"),
                      ("POST", "/api/projects/{project_id}/analysis/cancel"), ("POST", "/api/findings/{finding_id}/suggestion"),
                      ("POST", "/api/projects/{project_id}/chat"), ("DELETE", "/api/projects/{project_id}/chat"), ("POST", "/api/session"), ("DELETE", "/api/session")}
