"""Read-only access to an extracted project."""
import hashlib
import os
from pathlib import Path

from app.utils.security import IGNORED_DIRS, ProjectError, is_sensitive, resolve, walk

MAX_READ_BYTES = 1_000_000
MAX_TREE = 8000


def read_text(path: Path, limit: int = MAX_READ_BYTES) -> str | None:
    """A text file's contents with normal line endings, or None if it is binary or too large."""
    if path.stat().st_size > limit:
        return None
    data = path.read_bytes()
    if b"\x00" in data[:8000]:
        return None
    return data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n").replace("\r", "\n")


def fingerprint(root: Path) -> str:
    """A hash over every path and byte, used to prove that analysis left the upload untouched."""
    h = hashlib.sha256()
    for full, rel in walk(root, ignored=set()):
        h.update(rel.encode() + b"\0" + hashlib.sha256(full.read_bytes()).digest())
    return h.hexdigest()


def tree(root: Path) -> dict:
    """Flat listing, folders included. Build and dependency folders are listed but not expanded."""
    root, entries = root.resolve(), []
    for dirpath, dirnames, filenames in os.walk(root):
        base = Path(dirpath)
        dirnames.sort()
        for name in dirnames:
            entries.append({"path": (base / name).relative_to(root).as_posix(), "name": name, "type": "directory",
                            "size": 0, "ignored": name in IGNORED_DIRS})
        for name in sorted(filenames):
            entries.append({"path": (base / name).relative_to(root).as_posix(), "name": name, "type": "file",
                            "size": (base / name).stat().st_size, "ignored": False})
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS]
        if len(entries) > MAX_TREE:
            break
    return {"entries": entries[:MAX_TREE], "truncated": len(entries) > MAX_TREE}


def view_file(root: Path, rel: str) -> dict:
    full, rel = resolve(root, rel)
    if is_sensitive(rel):
        raise ProjectError("This file may hold secrets, so it is never shown", 403)
    if not full.is_file():
        raise ProjectError("Not a file")
    size = full.stat().st_size
    content = read_text(full)
    note = None if content is not None else "This file is too large to show" if size > MAX_READ_BYTES else "Binary file"
    return {"path": rel, "size": size, "content": content, "note": note}
