"""Agent 2, Code Analyst: runs the rule-based checks, then has the model read the most important files.

A model finding is kept only if the code it quotes really is in the file. Nothing the model says is ever called confirmed.
"""
import re
from dataclasses import dataclass
from typing import Annotated, get_args

from pydantic import BaseModel, Field

from app.agents.common import RULES, Text, choice, numbered
from app.agents.llm import LLM
from app.schemas.analysis import Coverage, FileCoverage
from app.schemas.findings import SEVERITIES, Category, Finding
from app.schemas.project import ProjectScan, Skipped
from app.services.scanner_service import ProjectFiles

SYSTEM = f"""ROLE: CODE ANALYST
You review source code for real problems: logic bugs, missing error handling, missing input validation, security weaknesses,
performance problems and incomplete code. You see one part of one file, with line numbers.
{RULES}
- Report at most 5 problems, the most important first. An empty list is a good answer when the code is fine.
- Do not report style, naming, missing comments or unusual but correct code.
- "evidence" must be copied exactly from the file, without the line number. Findings whose evidence is not in the file are discarded.
- Other files are not shown. If a problem depends on code you cannot see, set needs_manual_check to true.
- Severity: Critical = data loss or full compromise is likely; High = serious security hole or failure in normal use; Medium = failure in some cases; Low = minor."""

MODEL_CATEGORIES = [c for c in get_args(Category) if c != "Duplication"]
OVERLAP = 5


class FindingItem(BaseModel):
    title: Text = Field(description="Short name of the problem")
    severity: Annotated[str, choice(SEVERITIES, "Low")] = Field(json_schema_extra={"enum": SEVERITIES})
    category: Annotated[str, choice(MODEL_CATEGORIES, "Code quality")] = Field(json_schema_extra={"enum": MODEL_CATEGORIES})
    description: Text = Field(description="What is wrong")
    why_it_matters: Text = Field(description="What could happen because of it")
    evidence: Text = Field(description="1-3 lines copied exactly from the file")
    confidence: Annotated[str, choice(["High", "Medium", "Low"], "Low")] = Field(json_schema_extra={"enum": ["High", "Medium", "Low"]})
    needs_manual_check: bool = False
    next_step: Text = Field(description="What the developer should do next")


class ReviewReply(BaseModel):
    findings: list[FindingItem] = []


@dataclass
class Chunk:
    path: str
    start: int
    end: int
    text: str


def plan_review(scan: ProjectScan, files: ProjectFiles, max_chars: int, max_chunks: int, per_file: int) -> tuple[list[Chunk], Coverage]:
    """Choose what the model reads, most important files first, and record everything it will not read."""
    chunks: list[Chunk] = []
    coverage = Coverage()
    for f in sorted((f for f in scan.files if f.kind == "source"), key=lambda f: (-f.importance, f.path)):
        if not f.importance:
            reason = ("Deep analysis covers Python, JavaScript and TypeScript only" if files.parsed(f.path) is None else "Too short to review")
            coverage.not_reviewed.append(Skipped(path=f.path, reason=reason))
            continue
        lines, start, mine = files.safe(f.path).splitlines(), 1, []
        while start <= len(lines) and len(mine) < per_file and len(chunks) + len(mine) < max_chunks:
            size, end = 0, start - 1
            while end < len(lines) and (size + len(lines[end][:300]) + 8 <= max_chars or end < start):
                size += len(lines[end][:300]) + 8
                end += 1
            mine.append(Chunk(f.path, start, end, numbered(lines[start - 1: end], start)))
            if end >= len(lines):
                break
            start = max(end + 1 - OVERLAP, start + 1)
        if mine:
            chunks += mine
            coverage.model_reviewed.append(FileCoverage(path=f.path, lines=f.lines, reviewed_lines=min(mine[-1].end, f.lines)))
        else:
            coverage.not_reviewed.append(Skipped(path=f.path, reason="Outside the review limit (MAX_REVIEW_CHUNKS); checked by rules only"))
    return chunks, coverage


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


def locate(evidence: str, chunk: Chunk, lines: list[str]) -> tuple[int, int] | None:
    """Where the quoted code really is, ignoring spacing, or None if it is not in the reviewed part."""
    wanted = [_squash(re.sub(r"^\s*\d+\|\s?", "", x)) for x in evidence.strip().strip("`").splitlines()]
    wanted = [x for x in wanted if x and x != "..."]
    if sum(map(len, wanted)) < 6:            # "}" or "pass" proves nothing
        return None
    code = [(n, _squash(lines[n - 1])) for n in range(chunk.start, chunk.end + 1) if lines[n - 1].strip()]
    for i in range(len(code)):
        window = code[i: i + len(wanted)]
        if len(window) == len(wanted) and all(w == c or (len(w) >= 6 and w in c) for w, (_, c) in zip(wanted, window)):
            return window[0][0], window[-1][0]
    joined = _squash(evidence)                # the model may have joined several lines into one
    for i in range(len(code)):
        text = ""
        for j in range(i, min(i + 8, len(code))):
            text += code[j][1]
            if joined in text and joined not in text[len(code[i][1]):]:      # start at the first line that is needed
                return code[i][0], code[j][0]
    return None


def review(llm: LLM, chunk: Chunk, files: ProjectFiles, known: list[Finding]) -> tuple[list[Finding], int]:
    """Have the model read one chunk. Returns (verified findings, number discarded)."""
    lines = files.safe(chunk.path).splitlines()
    here = [f for f in known if f.file == chunk.path and f.line_start and chunk.start <= f.line_start <= chunk.end]
    already = "\n".join(f"- line {f.line_start}: {f.title}" for f in here[:10])
    part = f"lines {chunk.start}-{chunk.end} of {len(lines)}"
    reply = llm.generate(SYSTEM, f'<file path="{chunk.path}" part="{part}">\n{chunk.text}\n</file>\n\n'
                                 + (f"Already reported, do not repeat:\n{already}\n\n" if already else "") + "Report the real problems in this code.", ReviewReply)
    kept, dropped = [], 0
    for item in reply.findings[:5]:
        place = locate(item.evidence, chunk, lines)
        if place is None or not item.title.strip() or not item.description.strip():
            dropped += 1
            continue
        kind = ("Needs manual check" if item.needs_manual_check or item.confidence == "Low" else "Security risk" if item.category == "Security"
                else "Code quality" if item.category in {"Code quality", "Complexity"} else "Potential defect")
        kept.append(Finding(title=item.title.strip()[:120], severity=item.severity, category=item.category, kind=kind, file=chunk.path,
                            line_start=place[0], line_end=place[1], description=item.description.strip(), why_it_matters=item.why_it_matters.strip(),
                            evidence="\n".join(lines[place[0] - 1: place[1]])[:1200],
                            confidence="Medium" if item.confidence == "High" else item.confidence,       # unverified, so never "High"
                            next_step=item.next_step.strip(), source="model"))
    return kept, dropped


def consolidate(findings: list[Finding]) -> list[Finding]:
    """Remove repeats (rule findings win) and put the most serious first."""
    kept: list[Finding] = []
    for f in sorted(findings, key=lambda f: f.source != "rule"):
        same = (f.source == "model" and any(
            k.file == f.file and k.line_start and f.line_start and abs(k.line_start - f.line_start) <= 2
            and (k.category == f.category or _squash(k.title.lower()) == _squash(f.title.lower())) for k in kept))
        if not same:
            kept.append(f)
    level = {"High": 0, "Medium": 1, "Low": 2}
    return sorted(kept, key=lambda f: (SEVERITIES.index(f.severity), level[f.confidence], f.file, f.line_start or 0))
