"""Safe ZIP extraction. Uploaded archives are untrusted and nothing in them is ever executed."""
import shutil
import stat
import unicodedata
import zipfile
import zlib
from collections import Counter
from pathlib import Path, PurePosixPath

from app.core.config import get_settings
from app.utils.security import SKIP_ON_IMPORT, ProjectError, is_sensitive

CHUNK = 64 * 1024
MAX_DEPTH = 30
MAX_PATH = 400
RATIO_FLOOR = 10 * 1024 * 1024   # small archives may compress very well; only police the ratio above this
MAX_RATIO = 100
MAX_ENTRIES = 300_000              # entries of any kind, including the skipped node_modules


def _clean_name(raw: str) -> str:
    name = raw.replace("\\", "/")
    if "\x00" in name or name.startswith("/") or (len(name) > 1 and name[1] == ":"):
        raise ProjectError(f"Archive contains an unsafe path: {raw[:100]!r}")
    parts = [p for p in name.split("/") if p not in ("", ".")]
    if ".." in parts:
        raise ProjectError(f"Archive contains a path traversal entry: {raw[:100]!r}")
    return "/".join(parts)


def _plan(zf: zipfile.ZipFile) -> tuple[list[tuple[zipfile.ZipInfo, str]], list[dict]]:
    """Validate every entry BEFORE writing anything. Returns (files to extract, what is left out and why)."""
    s = get_settings()
    infos = zf.infolist()
    if len(infos) > MAX_ENTRIES:
        raise ProjectError("Archive contains too many entries", 413)
    files, seen, declared, packed = [], {}, 0, 0
    folders: Counter = Counter()
    skipped: list[dict] = []
    for info in infos:
        rel = _clean_name(info.filename)       # traversal is refused everywhere, even in folders that are skipped
        parts = PurePosixPath(rel).parts
        if not rel or info.is_dir() or rel.endswith(".DS_Store"):
            continue
        ignored = next((i for i, p in enumerate(parts) if p in SKIP_ON_IMPORT), None)
        if ignored is not None:
            folders["/".join(parts[: ignored + 1])] += 1
            continue
        if stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG, stat.S_IFDIR):
            skipped.append({"path": rel, "reason": "Link or special file"})
            continue
        if len(parts) > MAX_DEPTH or len(rel) > MAX_PATH or any(len(p.encode()) > 255 for p in parts):
            raise ProjectError("Archive contains paths that are too long or too deeply nested")
        if is_sensitive(rel):
            skipped.append({"path": rel, "reason": "May hold secrets, so it was not stored or analysed"})
            continue
        if info.file_size > s.max_file_size_mb * 1024 * 1024:
            skipped.append({"path": rel, "reason": f"Larger than {s.max_file_size_mb} MB"})
            continue
        if info.flag_bits & 0x1:
            raise ProjectError("Password-protected archives are not supported")
        key = unicodedata.normalize("NFC", rel).casefold()
        if key in seen:
            raise ProjectError(f"Archive contains duplicate filenames: {rel}")
        seen[key] = rel
        declared += info.file_size
        packed += info.compress_size
        files.append((info, rel))
    # A file must not also be used as a folder by another entry.
    for key in seen:
        parts = key.split("/")
        for i in range(1, len(parts)):
            if "/".join(parts[:i]) in seen:
                raise ProjectError("Archive uses the same name as both a file and a folder")
    if not files:
        raise ProjectError("The archive is empty (or holds only dependency, cache and secret files)")
    if len(files) > s.max_archive_files:
        raise ProjectError(f"Archive has more than {s.max_archive_files} files", 413)
    if declared > s.max_extracted_size_mb * 1024 * 1024:
        raise ProjectError(f"Archive expands to more than {s.max_extracted_size_mb} MB", 413)
    if declared > RATIO_FLOOR and declared > max(packed, 1) * MAX_RATIO:
        raise ProjectError("Archive has a suspicious compression ratio (possible ZIP bomb)", 413)
    skipped += [{"path": f"{name}/", "reason": f"Dependency, cache or version-control folder ({n} files)"}
                for name, n in sorted(folders.items())]
    return files, skipped


def extract(zip_path: Path, dest: Path) -> list[dict]:
    """Extract into `dest` (must not exist), dropping a single wrapper folder. Returns what was left out."""
    limit = get_settings().max_extracted_size_mb * 1024 * 1024
    staging = dest.parent / "incoming"
    shutil.rmtree(staging, ignore_errors=True)
    try:
        with zipfile.ZipFile(zip_path) as zf:
            files, skipped = _plan(zf)
            tops = {rel.split("/", 1)[0] for _, rel in files}
            prefix = next(iter(tops)) + "/" if len(tops) == 1 and all("/" in rel for _, rel in files) else ""
            total = 0
            for info, rel in files:
                target = staging / rel.removeprefix(prefix)
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, open(target, "xb") as out:
                    while chunk := src.read(CHUNK):   # count real bytes: declared sizes can lie
                        total += len(chunk)
                        if total > limit:
                            raise ProjectError("Archive expands past the size limit", 413)
                        out.write(chunk)
                target.chmod(0o644)  # never keep executable or special bits from the archive
        staging.rename(dest)
        return [{**s, "path": s["path"].removeprefix(prefix)} for s in skipped]
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, UnicodeError) as exc:
        raise ProjectError("That is not a valid ZIP file, or it is corrupted") from exc
    except OSError as exc:
        raise ProjectError("The archive could not be extracted (invalid file names?)") from exc
    finally:
        shutil.rmtree(staging, ignore_errors=True)
