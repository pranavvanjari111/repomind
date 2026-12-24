"""Agent 1, Architecture Analyst: explains what the project is and how it is put together.

The scanner has already established the facts. The model explains them, and everything it says about files is checked
against the project before it is kept.
"""
from pathlib import PurePosixPath

from pydantic import BaseModel, Field

from app.agents.common import RULES, Text, Texts, clip, numbered
from app.agents.llm import LLM
from app.schemas.analysis import Architecture, Component, FolderNote
from app.schemas.project import ProjectScan
from app.services.scanner_service import ProjectFiles

SYSTEM = f"""ROLE: ARCHITECTURE ANALYST
You explain an unfamiliar software project to a developer who has never seen it. You receive facts collected from the project
and parts of its most important files.
{RULES}"""


class OverviewReply(BaseModel):
    overview: Text = Field(description="2-4 sentences: what the project does and for whom")
    architecture: Text = Field(description="One or two short paragraphs: how the parts fit together")
    execution_flow: Texts = Field(default=[], description="3-7 steps describing what happens when the application runs, naming files")
    unknowns: Texts = Field(default=[], description="What cannot be determined from the material shown")


class ComponentItem(BaseModel):
    name: Text
    responsibility: Text = Field(description="One or two sentences")
    files: Texts = Field(description="Exact paths from the file list")


class FolderItem(BaseModel):
    path: Text
    explanation: Text = Field(description="One sentence")


class ComponentsReply(BaseModel):
    components: list[ComponentItem] = Field(description="The 3-8 main components")
    folders: list[FolderItem] = Field(default=[], description="What each main folder contains")


def facts(scan: ProjectScan, limit: int = 5000) -> str:
    """The scan in compact form."""
    technologies = [t.name for t in scan.technologies if t.group not in {"Programming languages", "Libraries"}]
    rows = [f"Languages: {', '.join(f'{x.name} ({x.lines} lines)' for x in scan.languages) or 'none recognised'}",
            f"Technologies: {', '.join(technologies) or 'none detected'}",
            f"Entry points: {', '.join(f'{e.path} ({e.reason})' for e in scan.entry_points[:8]) or 'none found'}",
            f"Test files: {len(scan.test_files)}. Documentation files: {len(scan.docs)}.",
            f"Databases in use: {', '.join(sorted({u.database for u in scan.database_uses})) or 'none found in source code'}"]
    if scan.routes:
        rows += ["API routes:"] + [f"- {r.method} {r.path} ({r.file}:{r.line})" for r in scan.routes[:25]]
    if scan.imports:
        rows += ["Imports between files:"] + [f"- {e.source} -> {e.target}" for e in scan.imports[:40]]
    return clip("\n".join(rows), limit)


def file_list(scan: ProjectScan, limit: int = 4000) -> str:
    files = sorted((f for f in scan.files if f.kind in {"source", "manifest", "config"}), key=lambda f: -f.importance)
    return clip("\n".join(f"- {f.path}" + (f": {', '.join(f.symbols[:6])}" if f.symbols else "") for f in files), limit)


def excerpts(scan: ProjectScan, files: ProjectFiles, budget: int) -> str:
    """README, manifests and the most important source files, shortened to fit the model's context."""
    readme = [f for f in scan.docs if PurePosixPath(f).name.lower().startswith("readme")][:1]
    source = [f.path for f in sorted(scan.files, key=lambda f: -f.importance) if f.importance]
    out, used = [], 0
    for path, share in [*((p, 2000) for p in readme), *((p, 900) for p in scan.manifests[:3]), *((p, 2200) for p in source)]:
        lines = files.safe(path).splitlines()
        body = clip(numbered(lines, 1) if path in source else "\n".join(lines), share)
        block = f'<file path="{path}">\n{body}\n</file>'
        if used + len(block) > budget:
            break
        out.append(block)
        used += len(block)
    return "\n\n".join(out)


def explain(llm: LLM, scan: ProjectScan, files: ProjectFiles) -> Architecture:
    room = llm.prompt_chars - len(SYSTEM) - 500
    known = facts(scan, room // 3)
    reply = llm.generate(SYSTEM, f"<facts>\n{known}\n</facts>\n\n{excerpts(scan, files, room - len(known))}\n\n"
                                 "Explain what this project does, its architecture and its execution flow.", OverviewReply)
    return Architecture(written_by_model=True, overview=reply.overview.strip(), description=reply.architecture.strip(),
                        flow=reply.execution_flow[:10], unknowns=reply.unknowns[:8])


def _path(text: str) -> str:
    return text.strip().strip("`").removeprefix("./").rstrip("/")


def components(llm: LLM, scan: ProjectScan) -> tuple[list[Component], list[FolderNote]]:
    """Name the main parts. Paths that do not exist are removed, and a component without any real file is dropped."""
    room = llm.prompt_chars - len(SYSTEM) - 500
    listing = file_list(scan, room // 2)
    folders = clip("\n".join(f"- {d.path} ({d.files} files)" for d in scan.folders if d.path.count("/") < 3), 1500)
    reply = llm.generate(SYSTEM, f"<facts>\n{facts(scan, room // 4)}\n</facts>\n\n<files>\n{listing}\n</files>\n\n<folders>\n{folders or '(none)'}\n</folders>\n\n"
                                 "List the main components with the files that belong to them, and explain the main folders.", ComponentsReply)
    paths, dirs = {f.path for f in scan.files}, {d.path for d in scan.folders}
    parts = []
    for c in reply.components[:10]:
        real = [p for p in dict.fromkeys(_path(x) for x in c.files) if p in paths or p in dirs]
        if real and c.name.strip():
            parts.append(Component(name=c.name.strip()[:80], responsibility=c.responsibility.strip(), files=real[:12]))
    notes = {_path(f.path): f.explanation.strip() for f in reply.folders}
    return parts, [FolderNote(path=p, explanation=text) for p, text in notes.items() if p in dirs and text]
