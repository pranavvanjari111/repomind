"""Builds the factual map of a project: files, technologies, entry points, routes and imports.

Everything here is worked out by code from the files themselves, with evidence. The agents receive this map, so the
model never has to guess what exists.
"""
import json
import posixpath
import re
import tomllib
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

from app.schemas.project import (ApiRoute, DatabaseUse, EntryPoint, Folder, HttpCall, ImportEdge, LanguageCount, ProjectScan,
                                 ScannedFile, Skipped, Technology)
from app.services.code_parser import DEEP_SUFFIXES, ParsedFile, parse
from app.services.tech_catalog import DEPENDENCIES, FILES, FOLDER_ROLES, GROUPS, IMPORTS, LANGUAGES
from app.utils.file_utils import read_text
from app.utils.security import IGNORED_DIRS, is_sensitive, redact, walk

MANIFESTS = {"package.json", "pyproject.toml", "Pipfile", "setup.py", "pom.xml", "build.gradle", "go.mod", "Cargo.toml", "Gemfile", "composer.json"}
CONFIG_NAMES = {"Dockerfile", "Makefile", "nginx.conf", "setup.cfg", "tox.ini", "pytest.ini", ".gitignore", ".dockerignore", ".eslintrc", ".prettierrc", ".babelrc"}
CONFIG_SUFFIXES = {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".properties", ".xml", ".gradle", ".example", ".sample", ".template"}
BINARY = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg", ".pdf", ".zip", ".gz", ".jar", ".war", ".class", ".exe", ".dll", ".so", ".pyc",
          ".woff", ".woff2", ".ttf", ".otf", ".eot", ".mp4", ".mov", ".webm", ".mp3", ".wav", ".bin", ".db", ".sqlite", ".sqlite3", ".pkl", ".parquet"}
GENERATED = re.compile(r"(\.min\.(js|css)|\.bundle\.js|\.map|package-lock\.json|yarn\.lock|pnpm-lock\.yaml|poetry\.lock|uv\.lock|\.lock)$")
LOCKFILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "uv.lock", "Pipfile.lock", "bun.lockb"}
ENTRY = re.compile(r"^(main|app|server|index|manage|__main__|wsgi|asgi)\.(py|[jt]sx?|mjs)$")
ENTRY_FOLDERS = {"", "src", "app", "server", "backend", "client", "frontend", "api", "web", "bin"}
TEST = re.compile(r"(^|/)(tests?|__tests__|e2e|cypress)/|(^|/)test_[^/]+\.py$|_test\.py$|\.(test|spec)\.[jt]sx?$|(^|/)conftest\.py$|Tests?\.java$")
DATABASE_FILE = re.compile(r"(^|/)(db|database|migrations|prisma)/|(^|/)(db|database|models?)\.(py|[jt]s)$|\.(sql|prisma)$", re.I)
ROLE_WEIGHT = {"routes": 45, "routers": 45, "controllers": 45, "api": 40, "services": 40, "middleware": 35, "middlewares": 35, "models": 30, "core": 30,
               "db": 30, "database": 30, "agents": 40, "pages": 25, "components": 15, "hooks": 20, "context": 20, "store": 20, "utils": 10, "config": 15}
JAVA_ROUTE = re.compile(r'@(Get|Post|Put|Patch|Delete|Request)Mapping\s*(?:\(\s*(?:value\s*=\s*|path\s*=\s*)?"([^"]*)")?')


class ProjectFiles:
    """Cached, read-only access to a project's text for one analysis. Text for the model always has secrets removed."""

    def __init__(self, root: Path):
        self.root = root
        self.paths: dict[str, Path] = {}
        self._raw: dict[str, str | None] = {}
        self._parsed: dict[str, ParsedFile | None] = {}

    def __contains__(self, rel: str) -> bool:
        return rel in self.paths

    def raw(self, rel: str) -> str:
        if rel not in self._raw:
            self._raw[rel] = read_text(self.paths[rel])
        return self._raw[rel] or ""

    def is_text(self, rel: str) -> bool:
        self.raw(rel)
        return self._raw[rel] is not None

    def safe(self, rel: str) -> str:
        """The file with likely credentials replaced. Same number of lines as the original."""
        return redact(self.raw(rel), rel)[0]

    def parsed(self, rel: str) -> ParsedFile | None:
        if rel not in self._parsed:
            self._parsed[rel] = parse(self.raw(rel), PurePosixPath(rel).suffix.lower())
        return self._parsed[rel]


def count_lines(text: str) -> int:
    return text.count("\n") + (0 if not text or text.endswith("\n") else 1)


def scan(root: Path, already_skipped: list[dict]) -> tuple[ProjectScan, ProjectFiles]:
    files = ProjectFiles(root)
    excluded = [Skipped(**s) for s in already_skipped]
    binary: Counter = Counter()
    scanned: list[ScannedFile] = []

    for full in sorted(p for p in root.rglob("*") if p.is_dir() and p.name in IGNORED_DIRS):
        if not any(part in IGNORED_DIRS for part in full.relative_to(root).parts[:-1]):
            excluded.append(Skipped(path=full.relative_to(root).as_posix() + "/", reason="Build output, dependency or cache folder"))

    file_count, folders = 0, set()
    for full, rel in walk(root):
        path = PurePosixPath(rel)
        file_count += 1
        folders.update(str(p) for p in path.parents if str(p) != ".")
        files.paths[rel] = full
        if path.suffix.lower() in BINARY:
            binary[path.suffix.lower()] += 1
            continue
        if is_sensitive(rel):
            excluded.append(Skipped(path=rel, reason="May hold secrets"))
            continue
        if GENERATED.search(path.name):
            excluded.append(Skipped(path=rel, reason="Generated file"))
            continue
        if not files.is_text(rel):
            excluded.append(Skipped(path=rel, reason="Binary or larger than 1 MB"))
            continue
        parsed = files.parsed(rel)
        scanned.append(ScannedFile(path=rel, size=full.stat().st_size, lines=count_lines(files.raw(rel)), language=LANGUAGES.get(path.suffix.lower()),
                                   kind=_kind(path), symbols=parsed.symbols[:40] if parsed else []))
    excluded += [Skipped(path=f"*{suffix}", reason=f"Images, media and other binary files ({n})") for suffix, n in sorted(binary.items())]

    imports, uses, unresolved = _imports(files, scanned)
    entries = _entry_points(files, scanned)
    _rank(scanned, imports, entries)
    technologies = _technologies(files, scanned, unresolved)
    routes, calls = _routes(files, scanned, {t.name for t in technologies})

    lang_files, lang_lines = Counter(), Counter()
    for f in scanned:
        if f.language:
            lang_files[f.language] += 1
            lang_lines[f.language] += f.lines
    per_folder = Counter(str(PurePosixPath(f.path).parent) for f in scanned)
    scan_result = ProjectScan(
        file_count=file_count, folder_count=len(folders), total_lines=sum(f.lines for f in scanned),
        languages=[LanguageCount(name=n, files=lang_files[n], lines=c) for n, c in lang_lines.most_common()],
        technologies=technologies, entry_points=entries,
        config_files=[f.path for f in scanned if f.kind == "config"], manifests=[f.path for f in scanned if f.kind == "manifest"],
        docs=[f.path for f in scanned if f.kind == "docs"], test_files=[f.path for f in scanned if f.kind == "test"],
        database_files=[f.path for f in scanned if DATABASE_FILE.search(f.path) and f.kind in {"source", "other"}],
        routes=routes, http_calls=calls, imports=imports, database_uses=uses,
        folders=[Folder(path=d, files=per_folder[d], role=FOLDER_ROLES.get(PurePosixPath(d).name.lower())) for d in sorted(folders)],
        files=scanned, excluded=excluded,
    )
    return scan_result, files


def _kind(path: PurePosixPath) -> str:
    rel, suffix = str(path), path.suffix.lower()
    if path.name in MANIFESTS or re.match(r"requirements[\w.-]*\.txt$", path.name):
        return "manifest"
    if TEST.search(rel) and LANGUAGES.get(suffix):
        return "test"
    if re.search(r"\.config\.[cm]?[jt]s$", path.name) or path.name in CONFIG_NAMES or path.name.startswith("docker-compose") or suffix in CONFIG_SUFFIXES:
        return "config"
    if suffix in {".md", ".rst", ".txt"}:
        return "docs"
    if suffix in {".css", ".scss"}:
        return "style"
    return "source" if LANGUAGES.get(suffix) else "other"


# ---------- imports between project files ----------

def _imports(files: ProjectFiles, scanned: list[ScannedFile]):
    known = {f.path for f in scanned}
    edges: dict[tuple[str, str], ImportEdge] = {}
    uses: dict[tuple[str, str], DatabaseUse] = {}
    outside: dict[str, str] = {}             # external module -> first place it is imported
    for f in scanned:
        parsed = files.parsed(f.path)
        if not parsed:
            continue
        python = f.path.endswith(".py")
        for module, line in parsed.imports:
            target = _python_target(module, f.path, known) if python else _js_target(module, f.path, known)
            if target:
                if target != f.path:
                    edges.setdefault((f.path, target), ImportEdge(source=f.path, target=target, line=line))
                continue
            package = module.split(".")[0].lower() if python else _js_package(module)
            if not package or module.startswith("."):
                continue
            outside.setdefault(package, f"{f.path}:{line}")
            tech = IMPORTS.get(package) or DEPENDENCIES.get(package)
            if tech and tech[1] == "Database" and f.kind != "test":
                uses.setdefault((tech[0], f.path), DatabaseUse(database=tech[0], file=f.path, line=line))
    return list(edges.values()), list(uses.values()), outside


def _python_target(module: str, importer: str, known: set[str]) -> str | None:
    parents = [str(p) for p in PurePosixPath(importer).parents]          # nearest first, "." last
    if module.startswith("."):
        level = len(module) - len(module.lstrip("."))
        if level > len(parents):
            return None
        bases, module = [parents[level - 1]], module.lstrip(".")
    else:
        bases = parents
    parts = module.split(".") if module else []
    for base in bases:
        # The longest match wins; the last part may be a name inside the module rather than a module.
        for size in (len(parts), len(parts) - 1):
            if size < 1:
                continue
            stem = posixpath.normpath(posixpath.join(base, *parts[:size]))
            for candidate in (f"{stem}.py", f"{stem}/__init__.py"):
                if candidate in known:
                    return candidate
    return None


def _js_target(module: str, importer: str, known: set[str]) -> str | None:
    if module.startswith("."):
        stems = [posixpath.normpath(posixpath.join(posixpath.dirname(importer), module))]
    elif module.startswith(("@/", "~/")):                                 # common alias for the src folder
        stems = [posixpath.normpath(posixpath.join(str(p), folder, module[2:]))
                 for p in PurePosixPath(importer).parents for folder in ("src", "")]
    else:
        return None
    for stem in stems:
        bare = re.sub(r"\.[cm]?jsx?$", "", stem)                          # TypeScript imports "./x.js" for x.ts
        for candidate in [stem, *(base + end for base in dict.fromkeys([stem, bare])
                                  for end in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".vue", "/index.ts", "/index.tsx", "/index.js", "/index.jsx"))]:
            if candidate in known:
                return candidate
    return None


def _js_package(module: str) -> str:
    if module.startswith("node:"):
        return module
    return "/".join(module.split("/")[:2]) if module.startswith("@") else module.split("/")[0]


# ---------- entry points and importance ----------

def _entry_points(files: ProjectFiles, scanned: list[ScannedFile]) -> list[EntryPoint]:
    out: dict[str, str] = {}
    known = {f.path for f in scanned}
    for f in scanned:
        path = PurePosixPath(f.path)
        if path.name == "package.json":
            data = _json(files.raw(f.path))
            scripts = data.get("scripts") if isinstance(data.get("scripts"), dict) else {}
            mentioned = [data["main"]] if isinstance(data.get("main"), str) else []
            mentioned += [m for s in scripts.values() if isinstance(s, str) for m in re.findall(r"(?:node|nodemon|tsx|ts-node)\s+([\w./-]+\.[cm]?[jt]s)\b", s)]
            for m in mentioned:
                if (target := posixpath.normpath(posixpath.join(str(path.parent), m))) in known:
                    out.setdefault(target, f"Started by {f.path}")
        elif f.kind == "source" and path.suffix == ".py" and re.search(r"^if __name__ == ['\"]__main__['\"]", files.raw(f.path), re.M):
            out[f.path] = "Has a __main__ block"
        elif f.kind == "source" and path.suffix == ".java" and "public static void main" in files.raw(f.path):
            out[f.path] = "Has a main method"
    for f in scanned:
        path = PurePosixPath(f.path)
        if f.kind == "source" and ENTRY.match(path.name) and (path.parent.name if str(path.parent) != "." else "") in ENTRY_FOLDERS:
            out.setdefault(f.path, "Conventional entry file name")
    return [EntryPoint(path=p, reason=r) for p, r in sorted(out.items())][:30]


def _rank(scanned: list[ScannedFile], imports: list[ImportEdge], entries: list[EntryPoint]) -> None:
    """Order files by how much they matter for understanding and reviewing the project."""
    used_by = Counter(e.target for e in imports)
    starts = {e.path for e in entries}
    for f in scanned:
        path = PurePosixPath(f.path)
        if f.kind != "source" or path.suffix.lower() not in DEEP_SUFFIXES or f.lines < 3:
            continue
        roles = [ROLE_WEIGHT.get(p.lower(), 0) for p in path.parts[:-1]]
        f.importance = 10 + (60 if f.path in starts else 0) + max(roles, default=0) + min(used_by[f.path], 10) * 4 + min(f.lines // 40, 10)


# ---------- technologies ----------

def _json(text: str) -> dict:
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def _line_with(text: str, needle: str) -> int:
    for n, line in enumerate(text.splitlines(), 1):
        if needle.lower() in line.lower():
            return n
    return 1


def dependencies(files: ProjectFiles, rel: str) -> dict[str, tuple[str, int]]:
    """{package name: (version requirement, line)} declared in one manifest."""
    name, text = PurePosixPath(rel).name, files.raw(rel)
    if name == "package.json":
        data, out = _json(text), {}
        for key in ("dependencies", "devDependencies", "peerDependencies"):
            section = data.get(key)
            for dep, version in (section.items() if isinstance(section, dict) else []):
                out.setdefault(dep, (str(version), _line_with(text, f'"{dep}"')))
        return out
    if name.startswith("requirements"):
        rows = [(n, re.match(r"\s*([A-Za-z0-9][\w.-]*)(?:\[[^\]]*\])?\s*([^#;]*)", line)) for n, line in enumerate(text.splitlines(), 1)
                if not line.lstrip().startswith(("#", "-"))]
        return {m[1].lower(): (m[2].strip(), n) for n, m in rows if m}
    if name in {"pyproject.toml", "Pipfile"}:
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError:
            return {}
        project = data.get("project") or {}
        specs = list(project.get("dependencies") or []) + [d for group in (project.get("optional-dependencies") or {}).values() for d in group]
        found = {m[1].lower(): m[2].strip() for s in specs if isinstance(s, str) and (m := re.match(r"([\w.-]+)(?:\[[^\]]*\])?\s*([^;]*)", s))}
        for section in ((data.get("tool") or {}).get("poetry") or {}).get("dependencies"), data.get("packages"), data.get("dev-packages"):
            found.update({k.lower(): v if isinstance(v, str) else "" for k, v in (section or {}).items() if k.lower() != "python"})
        return {k: (v, _line_with(text, k)) for k, v in found.items()}
    if name == "pom.xml":
        return {m[1]: ("", text.count("\n", 0, m.start()) + 1) for m in re.finditer(r"<artifactId>\s*([\w.-]+)\s*</artifactId>", text)}
    if name == "build.gradle":
        return {m[1]: ("", text.count("\n", 0, m.start()) + 1) for m in
                re.finditer(r"""(?:mplementation|api|ompileOnly|untimeOnly|id)\s*\(?\s*["'](?:[\w.-]+:)?([\w.-]+)""", text)}
    return {}


def _technologies(files: ProjectFiles, scanned: list[ScannedFile], outside: dict[str, str]) -> list[Technology]:
    found: dict[str, Technology] = {}

    def add(name: str, group: str, evidence: str, framework: bool = False) -> None:
        tech = found.setdefault(name, Technology(name=name, group=group, framework=framework, evidence=[]))
        if evidence not in tech.evidence and len(tech.evidence) < 5:
            tech.evidence.append(evidence)

    by_language = defaultdict(list)
    for f in scanned:
        if f.language:
            by_language[f.language].append(f.path)
    for language, paths in by_language.items():
        add(language, "Programming languages", f"{len(paths)} file{'s' if len(paths) > 1 else ''}, e.g. {paths[0]}")
    declared: set[str] = set()
    for f in scanned:
        if f.kind == "manifest":
            for dep, (_, line) in dependencies(files, f.path).items():
                declared.add(dep)
                name, group, framework = DEPENDENCIES.get(dep, (dep, "Libraries", False))
                if group != "Libraries" or not dep.startswith("@types/"):
                    add(name, group, f"{f.path}:{line}", framework)
        if (known := FILES.get(PurePosixPath(f.path).name)):
            add(known[0], known[1], f.path)
    for package, where in outside.items():       # imported without being declared, or part of the standard library
        if package not in declared and (tech := IMPORTS.get(package) or DEPENDENCIES.get(package)):
            add(tech[0], tech[1], f"imported in {where}", tech[2])
    return sorted(found.values(), key=lambda t: (GROUPS.index(t.group), not t.framework, t.name.lower()))


# ---------- API routes and HTTP calls ----------

def _routes(files: ProjectFiles, scanned: list[ScannedFile], technologies: set[str]) -> tuple[list[ApiRoute], list[HttpCall]]:
    routes, calls = [], []
    for f in scanned:
        if f.kind != "source":
            continue
        if f.path.endswith(".java"):
            text = files.raw(f.path)
            routes += [ApiRoute(method="ANY" if m[1] == "Request" else m[1].upper(), path=m[2] or "/", file=f.path, line=text.count("\n", 0, m.start()) + 1)
                       for m in JAVA_ROUTE.finditer(text)]
        parsed = files.parsed(f.path)
        if not parsed:
            continue
        if f.path.endswith("urls.py") or "Django" not in technologies:
            routes += [ApiRoute(method=r.method, path=r.path, file=f.path, line=r.line) for r in parsed.routes
                       if r.method != "ANY" or "Django" in technologies]
        calls += [HttpCall(url=u, file=f.path, line=n) for u, n in parsed.http_calls]
    return routes, calls
