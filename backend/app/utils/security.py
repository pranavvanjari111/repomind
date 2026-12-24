"""Which paths inside an uploaded project may be touched, and removing secrets from text."""
import os
import re
import shutil
from pathlib import Path, PurePosixPath

from app.core.config import get_settings

ID_RE = re.compile(r"^[0-9a-f]{32}$")

# Never stored from an upload: dependency folders, caches and version-control metadata.
SKIP_ON_IMPORT = {".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache", ".pytest_cache",
                  ".ruff_cache", ".tox", "__MACOSX"}
# Stored (they may be real folders) and shown in the tree, but not analysed.
IGNORED_DIRS = SKIP_ON_IMPORT | {".idea", ".vscode", "dist", "build", "coverage", ".next", ".cache", "target", "vendor"}

SENSITIVE_NAMES = {".env", ".netrc", ".npmrc", ".pypirc", "id_rsa", "id_ed25519", "id_ecdsa", "credentials", "credentials.json"}
SENSITIVE_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".jks", ".keystore")
SENSITIVE_DIRS = {"secrets", ".ssh", ".aws"}
TEMPLATE_SUFFIXES = (".example", ".sample", ".template")


class ProjectError(Exception):
    """A refused or impossible operation. `status` is the HTTP status the API should answer with."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message, self.status = message, status


def is_sensitive(rel: str) -> bool:
    p = PurePosixPath(rel)
    name = p.name.lower()
    if any(part.lower() in SENSITIVE_DIRS for part in p.parts):
        return True
    if name.startswith(".env.") and name.endswith(TEMPLATE_SUFFIXES):
        return False  # .env.example and friends document variable names, not values
    return name in SENSITIVE_NAMES or name.startswith(".env.") or name.endswith(SENSITIVE_SUFFIXES)


def project_dir(project_id: str) -> Path:
    if not ID_RE.match(project_id):
        raise ProjectError("Project not found", 404)
    return Path(get_settings().data_dir).resolve() / "projects" / project_id


def source_dir(project_id: str) -> Path:
    """The extracted upload. Nothing in RepoMind writes here after extraction."""
    return project_dir(project_id) / "source"


def resolve(root: Path, rel: str) -> tuple[Path, str]:
    """Resolve a project-relative path that must exist, refusing anything that could leave `root`."""
    if not rel or "\x00" in rel or "\\" in rel or len(rel) > 1000 or os.path.isabs(rel) or re.match(r"^[A-Za-z]:", rel):
        raise ProjectError("Invalid path")
    root = root.resolve()
    full = (root / rel).resolve()  # follows symlinks, so a link pointing outside is caught below
    if root not in full.parents:
        raise ProjectError("That path is outside the project")
    if not full.exists():
        raise ProjectError("No such file in this project", 404)
    return full, full.relative_to(root).as_posix()


def walk(root: Path, ignored: set[str] = IGNORED_DIRS):
    """Yield (absolute, relative) for regular files, in stable order. Symlinks are never followed."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in ignored and not os.path.islink(os.path.join(dirpath, d)))
        for name in sorted(filenames):
            full = Path(dirpath) / name
            if not full.is_symlink():
                yield full, full.relative_to(root).as_posix()


def remove_tree(path: Path) -> None:
    """Delete a directory, only if it is strictly inside the data folder."""
    root = Path(get_settings().data_dir).resolve() / "projects"
    if root in path.resolve().parents and path.exists():
        shutil.rmtree(path)


# ---------- secrets inside ordinary files ----------

REDACTED = "[REDACTED]"
_KEY = r"[\w.-]*(?:passw(?:or)?d|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|client[_-]?secret|credential)[\w.-]*"
_TOKENS = [
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bsk_(?:live|test)_[A-Za-z0-9]{16,}\b"),
    re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
]
_PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S)
_URL_PASSWORD = re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s:/@\"'`]+:)([^\s@/\"'`]+)(@)", re.I)
_QUOTED = re.compile(rf"""((?<![\w.-]){_KEY}["']?\s*(?::\s*\w+\s*)?[:=]\s*)(["'`])([^"'`\n]{{4,}})\2""", re.I)
_BARE = re.compile(rf"""^(\s*(?:-\s*)?(?:export\s+)?["']?{_KEY}["']?\s*[:=]\s*)([^\s"'#][^\s#]{{3,}})""", re.I | re.M)
_CONFIG = re.compile(r"\.(ya?ml|toml|ini|cfg|conf|properties|env|example|sample|template|txt|md)$", re.I)
_PLACEHOLDER = re.compile(
    r"^(your|my|the)?[-_ ]?(x{3,}|\*{3,}|\.{3,}|<.*>|\$\{?.*|\{\{.*|%.*%|change.?me.*|replace.*|placeholder.*|example.*|dummy.*|none|null|true|false|required|optional"
    r"|(?:enter|your|insert)[-_ ].*|password|passwd|secret|token|string|text|hidden|bearer|api[-_ ]?key)$", re.I)

_PLAIN_NAME = re.compile(r"^[a-z]+(?:[_:./-][a-z]+)*$", re.I)


def _is_placeholder(value: str) -> bool:
    # Prose ("Invalid password format") and identifiers of form fields are not credentials.
    return bool(_PLACEHOLDER.match(value.strip())) or " " in value.strip() or value.startswith(("process.env", "os.environ", "env."))


def redact(text: str, path: str = "") -> tuple[str, list[int]]:
    """Replace likely credentials. Returns the text with the same number of lines, and the 1-based lines affected."""
    lines: set[int] = set()

    def note(m: re.Match) -> None:
        lines.add(text.count("\n", 0, m.start()) + 1)

    def keep_lines(m):
        note(m)
        return REDACTED + "\n" * m.group().count("\n")

    def quoted(m):
        # TOKEN_KEY = "app_token" is the name of a setting, not a credential.
        a_name = _PLAIN_NAME.match(m.group(3)) and not re.search(r"passw|pwd|secret", m.group(1), re.I)
        if a_name or _is_placeholder(m.group(3)):
            return m.group()
        note(m)
        return f"{m.group(1)}{m.group(2)}{REDACTED}{m.group(2)}"

    def bare(m):
        if _is_placeholder(m.group(2)) or REDACTED in m.group(2):
            return m.group()
        note(m)
        return m.group(1) + REDACTED

    def url(m):
        if _is_placeholder(m.group(2)):
            return m.group()
        note(m)
        return m.group(1) + REDACTED + m.group(3)

    # Every replacement keeps the line count, so line numbers stay valid between steps.
    for pattern, replace in [(_PRIVATE_KEY, keep_lines), *((p, keep_lines) for p in _TOKENS), (_URL_PASSWORD, url), (_QUOTED, quoted)]:
        text = pattern.sub(replace, text)
    if _CONFIG.search(path):
        text = _BARE.sub(bare, text)
    return text, sorted(lines)
