"""Answers questions about files, folders and code directly from the project, without the model.

"Where is X", "what is in folder Y" and "show the code of Z" have one right answer, so code gives it: at once, and with
the code copied exactly. A question is only answered here if every meaningful word in it was understood; anything else is
left to the model.
"""
import difflib
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from app.core.config import get_settings
from app.schemas.chat import ChatMessage, ChatSource
from app.schemas.project import ProjectScan
from app.services.scanner_service import ProjectFiles, count_lines
from app.utils.security import is_sensitive, redact

WHERE = {"where", "wheres", "find", "locate", "located", "location", "path", "exist", "exists", "defined", "present"}
CODE = {"code", "source", "content", "contents", "show", "display", "print", "view", "open", "give", "send", "lines", "line"}
CONTENT = {"code", "source", "content", "contents"}
FILLER = WHERE | CODE | set("""a an the this that these those it its i me my we you us can could would will please pls want need to see get tell is are was be there
    here what whats which who in inside into within of from for on at with and or also all any every some file files folder folders directory directories dir subfolder
    subfolders zip project repo repository codebase uploaded function functions method methods class component module named called name full complete entire whole exact
    actual proper standard format formate formatted list have has contain contains contained kept stored placed""".split())
THIS = {"this", "that", "it", "its", "these", "those", "same"}
FENCE = {"py": "python", "js": "javascript", "mjs": "javascript", "cjs": "javascript", "jsx": "jsx", "ts": "typescript", "tsx": "tsx", "md": "markdown", "yml": "yaml",
         "sh": "bash", "kt": "kotlin", "rs": "rust", "rb": "ruby", "cs": "csharp", "h": "c", "vue": "html", "svelte": "html", "txt": "text", "htm": "html", "ps1": "powershell"}
STRUCTURE = re.compile(r"\b(folder|project|directory|file|code)s?\s+(structure|tree|hierarchy|layout)\b|\b(structure|tree|hierarchy) of (the |this )?(project|zip|repo)", re.I)
LISTING = re.compile(r"\bhow many (files|folders)\b|\b(list|show|what|which|give)\b.*\b(files|folders|everything)\b|\b(what|show|list|give).*\b(in|inside|of)\b.*\b(zip|project|repo|repository|folder|codebase)\b", re.I)
RANGE = re.compile(r"\blines?\s+(\d+)\s*(?:-|–|to|and|until)\s*(\d+)", re.I)
MAX_LISTED = 60


@dataclass
class Targets:
    """What a question refers to, and the words that were not understood."""
    files: list[str] = field(default_factory=list)
    folders: list[str] = field(default_factory=list)
    symbols: list[tuple[str, str, int, int]] = field(default_factory=list)      # (name, file, first line, last line)
    missing: list[str] = field(default_factory=list)                            # looks like a file, but there is none
    unknown: list[str] = field(default_factory=list)
    words: set[str] = field(default_factory=set)
    lines: tuple[int, int] | None = None

    @property
    def found(self) -> bool:
        return bool(self.files or self.folders or self.symbols)


def fence(code: str, path: str = "") -> str:
    """A Markdown code block that backticks inside the code cannot close."""
    suffix = PurePosixPath(path).suffix.lstrip(".").lower()
    language = "dockerfile" if PurePosixPath(path).name == "Dockerfile" else FENCE.get(suffix, suffix)
    ticks = "`" * max(3, max((len(m) for m in re.findall(r"`+", code)), default=0) + 1)
    return f"{ticks}{language}\n{code}\n{ticks}"


def _span(start: int, end: int) -> str:
    return f"line {start}" if start == end else f"lines {start}–{end}"


def _ends(path: str, wanted: str) -> bool:
    return path == wanted or path.endswith("/" + wanted)


def understand(question: str, scan: ProjectScan, files: ProjectFiles, previous: ChatMessage | None) -> Targets:
    t = Targets()
    if m := RANGE.search(question):
        t.lines = (int(m[1]), int(m[2]))
        question = RANGE.sub(" line ", question)
    text = re.sub(r"\bzip\s+(folder|file)\b", "zip", question, flags=re.I)
    tokens = [x.strip("./-") if not re.match(r"\.\w", x) else x.rstrip("./-") for x in re.findall(r"[\w@.$/\\-]+", text.replace("\\", "/"))]
    t.words = {x.lower().replace("'", "") for x in tokens if x}
    folder_asked = bool(t.words & {"folder", "folders", "directory", "directories", "dir"})
    paths = [p for p in files.paths if not is_sensitive(p)]
    folders = [f.path for f in scan.folders]
    for token in dict.fromkeys(x for x in tokens if x):
        low = token.lower()
        by_path = [p for p in paths if _ends(p.lower(), low)]
        by_folder = [d for d in folders if _ends(d.lower(), low)]
        if by_path and ("." in token or "/" in token or token in {"Dockerfile", "Makefile"}):
            t.files += by_path
        elif low in FILLER and not (folder_asked and by_folder and low not in {"folder", "project"}):
            continue
        elif by_folder and (folder_asked or "/" in token):
            t.folders += by_folder
        else:
            exact = _symbols(token, files, scan, False)
            symbols = exact or (_symbols(low, files, scan, True) if len(token) > 3 else [])
            stems = [p for p in paths if PurePosixPath(p).stem.lower() == low]
            if symbols and not (stems and "file" in t.words):
                t.symbols += symbols
            elif stems:
                t.files += stems
            elif by_folder:
                t.folders += by_folder
            elif re.search(r"\w\.[a-z]\w{0,9}$", low) or low.startswith("."):
                t.missing.append(token)
            else:
                t.unknown.append(token)
    # "show me login from authController.js" means the function in that file.
    if t.symbols and t.files:
        inside = [s for s in t.symbols if s[1] in t.files]
        t.symbols, t.files = (inside, []) if inside else (t.symbols, t.files)
    if not t.found and not t.missing and t.words & THIS and previous:
        wants_folder = folder_asked and previous.folders
        t.folders = list(previous.folders) if wants_folder or not previous.sources else []
        t.files = [] if t.folders else list(dict.fromkeys(s.path for s in previous.sources if s.path in files))[:3]
    t.files, t.folders = list(dict.fromkeys(t.files)), list(dict.fromkeys(t.folders))
    return t


def _symbols(name: str, files: ProjectFiles, scan: ProjectScan, ignore_case: bool) -> list[tuple[str, str, int, int]]:
    out = []
    for f in scan.files:
        names = f.symbols if not ignore_case else [s.lower() for s in f.symbols]
        parsed = files.parsed(f.path) if name in names else None
        if parsed:
            same = lambda n: (n.lower() if ignore_case else n) == name      # noqa: E731
            out += [(x.name, f.path, x.start, x.end) for x in parsed.functions if same(x.name)]
            out += [(n, f.path, a, b) for n, a, b in parsed.class_ranges if same(n)]
    return sorted(set(out), key=lambda s: (s[1], s[2]))


def answer(question: str, scan: ProjectScan, files: ProjectFiles, t: Targets) -> ChatMessage | None:
    """The answer if this is a plain question about files or code, else None."""
    where, wants_code = bool(t.words & WHERE), bool(t.words & CODE)
    if t.missing and not t.found:
        return _missing(t.missing, scan, files)
    if not t.found and where and t.words & {"file", "folder", "directory"} and len(t.unknown) == 1:
        return _missing(t.unknown, scan, files)
    if not t.found:
        if STRUCTURE.search(question) and len(t.unknown) <= 1 or LISTING.search(question) and not set(t.unknown) - {"how", "many", "everything"}:
            return _folder("", scan)
        return None
    if t.unknown:
        return None                      # part of the question was not understood: let the model answer it
    if where or t.words & {"which"} and not wants_code and (t.files or t.symbols):
        return _where(t, scan)
    if t.symbols and wants_code:
        return _code([(p, a, b) for _, p, a, b in t.symbols], files)
    if t.files and wants_code:
        if len(t.files) > 3:
            return ChatMessage(role="assistant", kind="files", text=f"{len(t.files)} files match. Which one do you want to see?\n\n" + _bullets(t.files), sources=[ChatSource(path=p) for p in t.files[:12]])
        return _code([(p, *(t.lines or (1, 0))) for p in t.files], files)
    if t.folders:
        listing = [_folder(d, scan) for d in t.folders[:3]]
        message = ChatMessage(role="assistant", kind="files", text="\n\n".join(x.text for x in listing), sources=[s for x in listing for s in x.sources][:12], folders=t.folders[:3])
        if t.words & CONTENT:
            inside = [f.path for d in t.folders[:3] for f in scan.files if f.path.startswith(d + "/")]
            code = _code([(p, 1, 0) for p in inside], files) if inside else None
            if code:
                message.text += "\n\n### Code\n\n" + code.text
                message.note = code.note
        return message
    return None


def _bullets(paths: list[str]) -> str:
    more = f"\n- …and {len(paths) - MAX_LISTED} more" if len(paths) > MAX_LISTED else ""
    return "\n".join(f"- `{p}`" for p in paths[:MAX_LISTED]) + more


def _where(t: Targets, scan: ProjectScan) -> ChatMessage:
    out = []
    if t.symbols:
        out += [f"`{n}` is defined in `{p}:{a}` ({_span(a, b)})." for n, p, a, b in t.symbols[:20]]
        users = [e.source for e in scan.imports if e.target in {s[1] for s in t.symbols}]
        if users:
            out.append("Files that import from there: " + ", ".join(f"`{u}`" for u in dict.fromkeys(users[:10])) + ".")
    if t.files:
        out.append(f"The file is at `{t.files[0]}`." if len(t.files) == 1 else f"{len(t.files)} files match:\n\n{_bullets(t.files)}")
    if t.folders:
        out.append(f"The folder is at `{t.folders[0]}/`." if len(t.folders) == 1 else f"{len(t.folders)} folders match:\n\n" + _bullets([d + "/" for d in t.folders]))
    sources = [ChatSource(path=p, line=a) for _, p, a, _ in t.symbols] + [ChatSource(path=p) for p in t.files]
    return ChatMessage(role="assistant", kind="files", text="\n\n".join(out), sources=sources[:12], folders=t.folders[:3])


def _missing(names: list[str], scan: ProjectScan, files: ProjectFiles) -> ChatMessage:
    out = []
    for name in names[:3]:
        low = name.lower()
        left_out = next((x for x in scan.excluded if _ends(x.path.rstrip("/").lower(), low)), None)
        if left_out:
            out.append(f"`{left_out.path}` was in your ZIP, but it was left out. Reason: {left_out.reason[0].lower() + left_out.reason[1:]}.")
            continue
        text = f"There is no `{name}` in this project."
        known = {PurePosixPath(p).name.lower(): p for p in [*files.paths, *(d.path for d in scan.folders)] if not is_sensitive(p)}
        if close := difflib.get_close_matches(PurePosixPath(low).name, known, 5, 0.6):
            text += " Similar names:\n\n" + _bullets([known[c] for c in close])
        out.append(text)
    return ChatMessage(role="assistant", kind="files", text="\n\n".join(out))


def _folder(folder: str, scan: ProjectScan) -> ChatMessage:
    """What a folder contains, or the whole project for an empty name."""
    prefix = folder + "/" if folder else ""
    inside = [f for f in scan.files if f.path.startswith(prefix)]
    below = [d.path for d in scan.folders if d.path.startswith(prefix)]
    title = f"### `{folder}/`" if folder else "### Project structure"
    counts = f"{len(inside)} text file{'s' if len(inside) != 1 else ''}" + (f" in {len(below) + 1} folders" if below else "") + (f", {sum(f.lines for f in inside):,} lines" if inside else "")
    out = [title, counts + ("." if folder else f". {scan.file_count} files in total, including media and generated files.")]
    out.append(fence(_tree(folder or ".", prefix, [f.path for f in inside]), "tree.txt"))
    defined = [f"- `{f.path}`: {', '.join(f'`{s}`' for s in f.symbols[:8])}{' and others' if len(f.symbols) > 8 else ''}" for f in inside if f.symbols]
    if folder and defined:
        out.append("**Defined in these files**\n\n" + "\n".join(defined[:20]))
    return ChatMessage(role="assistant", kind="files", text="\n\n".join(out), folders=[folder] if folder else [],
                       sources=[ChatSource(path=f.path) for f in sorted(inside, key=lambda f: -f.importance)[:8]] if folder else [])


def _tree(name: str, prefix: str, paths: list[str]) -> str:
    root: dict = {}
    for p in paths:
        node = root
        for part in p.removeprefix(prefix).split("/"):
            node = node.setdefault(part, {})
    rows, limit = [f"{name}/"], 150

    def draw(node: dict, indent: str) -> None:
        items = sorted(node.items(), key=lambda kv: (not kv[1], kv[0].lower()))
        for i, (key, child) in enumerate(items):
            last = i == len(items) - 1
            rows.append(f"{indent}{'└── ' if last else '├── '}{key}{'/' if child else ''}")
            draw(child, indent + ("    " if last else "│   "))

    draw(root, "")
    return "\n".join(rows[:limit]) + (f"\n… {len(rows) - limit} more entries" if len(rows) > limit else "")


def _code(parts: list[tuple[str, int, int]], files: ProjectFiles) -> ChatMessage:
    """Exact code. `parts` holds (path, first line, last line); a last line of 0 means the end of the file."""
    room, out, sources, left, hidden = get_settings().max_code_lines, [], [], [], False
    for path, start, end in parts:
        if not files.is_text(path):
            out.append(f"`{path}` is not a text file, or is larger than 1 MB, so it cannot be shown.")
            continue
        raw = files.raw(path)
        total = count_lines(raw)
        if total == 0:
            out.append(f"`{path}` is empty.")
            continue
        if start > total:
            out.append(f"`{path}` has only {total} lines.")
            continue
        start, end = max(start, 1), min(end or total, total)
        if room <= 0:
            left.append(path)
            continue
        shown = min(end, start + room - 1)
        safe, secrets = redact(raw, path)
        hidden |= any(start <= n <= shown for n in secrets)
        room -= shown - start + 1
        out.append((f"**`{path}`**" if (start, shown) == (1, total) else f"**`{path}:{start}`** ({_span(start, shown)} of {total})") + "\n\n" + fence("\n".join(safe.splitlines()[start - 1: shown]), path))
        if shown < end:
            out.append(f"To see the rest, ask: *show lines {shown + 1} to {min(end, shown + get_settings().max_code_lines)} of {path}*")
        sources.append(ChatSource(path=path, line=start if start > 1 else None))
    if left:
        out.append(f"{len(left)} more file{'s' if len(left) > 1 else ''} not shown, to keep this answer short. Ask for one by name:\n\n" + _bullets(left))
    return ChatMessage(role="assistant", kind="files", text="\n\n".join(out), sources=sources[:12],
                       note="Likely passwords and keys are hidden as [REDACTED]." if hidden else "")


# ---------- choosing what the model reads ----------

COMMON = FILLER | set("""how why when does do did done work works working explain describe about use used uses using between make made create created write add change improve fix
    happens happen if then than not no yes should most more less very just only so but by as like think know understand summary summarize application app system""".split())
RELATED = {"auth": ("auth", "login", "token", "session"), "authentication": ("auth", "login", "token"), "login": ("login", "auth", "signin"), "database": ("database", "db", "mongo", "sql", "schema"),
           "api": ("api", "route", "router", "endpoint"), "endpoint": ("route", "router", "api"), "endpoints": ("route", "router", "api"), "password": ("password", "hash"),
           "payment": ("payment", "checkout", "stripe"), "email": ("email", "mail", "smtp"), "test": ("test", "assert"), "config": ("config", "settings", "env"), "error": ("error", "exception", "catch")}
WINDOW = 50


def search(question: str, scan: ProjectScan, files: ProjectFiles, limit: int = 8) -> list[tuple[str, int, int]]:
    """The parts of the project that share the most telling words with the question."""
    words = {w for w in re.findall(r"[a-z][a-z0-9_]{2,}", re.sub(r"([a-z])([A-Z])", r"\1 \2", question).lower()) if w not in COMMON}
    terms = {re.sub(r"(ies|ing|ed|es|s)$", "", w) if len(w) > 5 else w for word in words for w in RELATED.get(word, (word,))}
    if not terms:
        return []
    chunks, spread, read = [], Counter(), 0
    for f in scan.files:
        if f.size > 200_000 or read > 30_000_000 or f.kind == "style":
            continue
        read += f.size
        lines, path = files.raw(f.path).lower().splitlines(), f.path.lower()
        for start in range(0, max(len(lines), 1), WINDOW):
            text = "\n".join(lines[start: start + WINDOW])
            hits = {w: text.count(w) for w in terms if w in text}
            spread.update(hits.keys())
            in_path = sum(w in path for w in terms)
            if hits or in_path:
                chunks.append((f, start + 1, min(start + WINDOW, len(lines)), hits, in_path))
    total = len(chunks) or 1
    scored = [(sum(min(n, 4) * (1 + total / (1 + spread[w])) ** 0.5 for w, n in hits.items()) + 6 * in_path + f.importance / 40 - (3 if f.kind == "test" else 0), f.path, a, b)
              for f, a, b, hits, in_path in chunks]
    return [(p, a, b) for _, p, a, b in sorted(scored, key=lambda x: -x[0])[:limit]]
