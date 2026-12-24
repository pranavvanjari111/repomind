"""Module links and the Mermaid diagram, worked out from imports, matching URLs and database use. No model is involved."""
import re
from collections import Counter
from pathlib import PurePosixPath

from app.schemas.analysis import ModuleLink
from app.schemas.project import ProjectScan

MAX_MODULES = 12
ROOT = "(project root)"


def _segments(url: str) -> list[str]:
    url = re.sub(r"^https?://[^/]+", "", url).split("?")[0]
    return ["*" if s.startswith((":", "{", "<", "$")) else s.lower() for s in url.strip("/").split("/") if s]


def _matches(call: str, route: str) -> bool:
    """Whether a requested URL could reach a declared route. Router prefixes are unknown, so the end of the URL is compared."""
    a, b = _segments(call), _segments(route)
    if not b or len(b) > len(a):
        return False
    pairs = list(zip(a[-len(b):], b))
    return all(x == y or "*" in (x, y) for x, y in pairs) and any(x == y != "*" for x, y in pairs)


def build(scan: ProjectScan) -> tuple[list[ModuleLink], str | None, str]:
    """Returns (links between modules, Mermaid source or None, a note about the diagram)."""
    pairs = [(e.source, e.target, "imports", f"{e.source}:{e.line}") for e in scan.imports]
    tests = set(scan.test_files)
    pairs = [p for p in pairs if p[0] not in tests and p[1] not in tests]
    for call in scan.http_calls:
        if call.file in tests:
            continue
        # Either side may lack a prefix that is added elsewhere (router prefix, client base URL), so both are tried.
        longer = [r.file for r in scan.routes if r.file != call.file and r.file not in tests and _matches(call.url, r.path)]
        shorter = [r.file for r in scan.routes if r.file != call.file and r.file not in tests and _matches(r.path, call.url)]
        if len({f.split("/")[0] for f in longer + shorter}) == 1:         # several applications could match: no claim is made
            pairs.append((call.file, (longer or shorter)[0], "http", f"{call.file}:{call.line}"))
    pairs += [(u.file, f"db:{u.database}", "database", f"{u.file}:{u.line}") for u in scan.database_uses]

    links = _group(pairs, _modules(pairs))
    if not links:
        return [], None, "No imports, matching API calls or database use were found between modules, so there is not enough evidence for a diagram."
    note = "Drawn from imports in the source code"
    if any(link.kind == "http" for link in links):
        note += ", requested URLs that match declared routes"
    if any(link.kind == "database" for link in links):
        note += " and database packages in use"
    shown = _without_shortcuts(links)
    if len(shown) < len(links):
        note += f". To keep it readable, {len(links) - len(shown)} direct links that a longer path already implies are left out; the table lists all of them"
    return links, _mermaid(shown), note + "."


def _without_shortcuts(links: list[ModuleLink]) -> list[ModuleLink]:
    """Drop an import link when its target can still be reached through other import links."""
    targets: dict[str, set[str]] = {}
    for x in links:
        if x.kind != "http":
            targets.setdefault(x.source, set()).add(x.target)

    def reachable(start: str, goal: str) -> bool:
        stack, seen = [start], {start}
        while stack:
            for n in targets.get(stack.pop(), ()):
                if n == goal:
                    return True
                if n not in seen:
                    seen.add(n)
                    stack.append(n)
        return False

    kept = []
    for x in links:
        if x.kind == "imports":
            targets[x.source].remove(x.target)
            if reachable(x.source, x.target):
                continue
            targets[x.source].add(x.target)
        kept.append(x)
    return kept


def _modules(pairs) -> dict[str, str]:
    """Assign each file to a folder. Starts with the top folders and opens the biggest ones while the diagram stays readable."""
    files = {p for source, target, _, _ in pairs for p in (source, target) if not p.startswith("db:")}
    databases = {p for _, p, _, _ in pairs if p.startswith("db:")}

    def at(path: str, depth: int) -> str:
        return "/".join(PurePosixPath(path).parts[:-1][:depth]) or ROOT

    depth = dict.fromkeys(files, 1)
    closed: set[str] = set()
    while True:
        groups: dict[str, list[str]] = {}
        for f in sorted(files):
            groups.setdefault(at(f, depth[f]), []).append(f)
        options = [g for g, members in groups.items() if g not in closed and any(at(f, depth[f] + 1) != g for f in members)]
        if not options:
            return {f: at(f, depth[f]) for f in files}
        biggest = max(options, key=lambda g: (len(groups[g]), g))
        opened = {at(f, depth[f] + 1) for f in groups[biggest]}
        if len(groups) - 1 + len(opened) + len(databases) > MAX_MODULES:
            closed.add(biggest)
            continue
        for f in groups[biggest]:
            depth[f] += 1


def _group(pairs, modules: dict[str, str]) -> list[ModuleLink]:
    def module(path: str) -> str:
        return path[3:] if path.startswith("db:") else modules[path]

    counts, examples = Counter(), {}
    for source, target, kind, where in pairs:
        key = (module(source), module(target), kind)
        if key[0] != key[1]:
            counts[key] += 1
            examples.setdefault(key, where)
    return [ModuleLink(source=s, target=t, kind=k, count=n, example=examples[s, t, k]) for (s, t, k), n in sorted(counts.items())]


def _mermaid(links: list[ModuleLink]) -> str:
    ids: dict[str, str] = {}
    databases = {link.target for link in links if link.kind == "database"}
    out = ["flowchart LR"]
    for link in links:
        for name in (link.source, link.target):
            if name not in ids:
                ids[name] = f"m{len(ids)}"
                label = re.sub(r"[^\w ./()@+-]", "_", name)
                out.append(f'  {ids[name]}[("{label}")]' if name in databases else f'  {ids[name]}["{label}"]')
    arrows = {"imports": "-->", "http": "-. HTTP .->", "database": "-->"}
    out += [f"  {ids[link.source]} {arrows[link.kind]} {ids[link.target]}" for link in links]
    if len(ids) > 8:                 # long chains are too small to read from left to right
        out[0] = "flowchart TB"
    return "\n".join(out)
