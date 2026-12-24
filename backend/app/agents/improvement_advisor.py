"""Agent 3, Improvement Advisor: turns the analysis into prioritised advice, and drafts example fixes.

Suggested code is only returned as text. This module has no way to write to the project.
"""
import ast
import re
import textwrap
import warnings
from pathlib import PurePosixPath
from typing import Annotated

from pydantic import BaseModel, Field

from app.agents.architecture_agent import facts
from app.agents.common import RULES, Text, Texts, choice, clip
from app.agents.llm import LLM
from app.schemas.analysis import Architecture
from app.schemas.findings import CodeSuggestion, Finding, Recommendation
from app.schemas.project import ProjectScan
from app.services.code_parser import parse
from app.services.scanner_service import ProjectFiles

PRIORITIES = ["Critical", "High", "Medium", "Low"]
EFFORT = ["Easy", "Medium", "Hard"]

SYSTEM = f"""ROLE: IMPROVEMENT ADVISOR
You give a developer practical advice for improving their project, based on an architecture summary and a list of findings.
{RULES}
- Give 3 to 7 recommendations, the most valuable first. Combine findings that share one solution.
- Cover architecture, refactoring, performance, security and testing only where the material supports it.
- Respect the technologies the project already uses. "files" must be exact paths from the material."""

FIX_SYSTEM = f"""ROLE: IMPROVEMENT ADVISOR
You write an example fix for one problem. A developer will read it and apply it by hand.
{RULES}
- "suggested_code" replaces exactly the code between the <original> tags. Keep its language, style, names and indentation, and change only what the problem needs.
- Use only functions and libraries that appear in the material, the standard library, or packages you list under "imports".
- If a safe, complete fix is impossible with the material shown, set complete to false, explain why, and give a partial example or guidance."""


class RecommendationItem(BaseModel):
    title: Text
    priority: Annotated[str, choice(PRIORITIES, "Medium")] = Field(json_schema_extra={"enum": PRIORITIES})
    files: Texts = []
    current_situation: Text
    improvement: Text
    reason: Text
    steps: Texts = Field(description="2-5 concrete steps")
    complexity: Annotated[str, choice(EFFORT, "Medium")] = Field(json_schema_extra={"enum": EFFORT})


class AdviceReply(BaseModel):
    recommendations: list[RecommendationItem]


class FixReply(BaseModel):
    suggested_code: Text
    explanation: Text = Field(description="What was changed")
    why_better: Text
    imports: Texts = Field(default=[], description="New imports or packages the fix needs")
    assumptions: Texts = Field(default=[], description="Assumptions and limits")
    complete: bool = True


# ---------- recommendations ----------

def advise(llm: LLM, scan: ProjectScan, architecture: Architecture, findings: list[Finding]) -> list[Recommendation]:
    room = llm.prompt_chars - len(SYSTEM) - 300
    listing = "\n".join(f"- [{f.severity}] {f.file}:{f.line_start or '?'} {f.title}: {f.description[:160]}" for f in findings[:40])
    links = "\n".join(f"- {x.source} -> {x.target} ({x.kind}, {x.count})" for x in architecture.links[:20])
    user = (f"<facts>\n{facts(scan, room // 4)}\n</facts>\n\n<architecture>\n{clip(architecture.overview + chr(10) + architecture.description, room // 5)}\n{links}\n</architecture>\n\n"
            f"<findings>\n{clip(listing, room // 3) or '(none)'}\n</findings>\n\nRecommend improvements.")
    reply = llm.generate(SYSTEM, user, AdviceReply)
    known = {f.path for f in scan.files} | {d.path for d in scan.folders}
    out = []
    for r in reply.recommendations[:8]:
        if r.title.strip() and r.improvement.strip():
            related = [p for p in dict.fromkeys(re.sub(r":\d.*$", "", x).removeprefix("./").rstrip("/") for x in r.files) if p in known]
            out.append(Recommendation(title=r.title.strip()[:140], priority=r.priority, related=related[:8], current_situation=r.current_situation.strip(),
                                      improvement=r.improvement.strip(), reason=r.reason.strip(), steps=r.steps[:7], complexity=r.complexity, source="model"))
    return out


def rule_recommendations(scan: ProjectScan, findings: list[Finding]) -> list[Recommendation]:
    """Advice that follows directly from the scan, available even without a model."""
    out: list[Recommendation] = []

    def add(title, priority, related, now, better, reason, steps, effort):
        out.append(Recommendation(title=title, priority=priority, related=related, current_situation=now, improvement=better, reason=reason,
                                  steps=steps, complexity=effort, source="rule"))

    # Findings from one rule in several places are one job.
    groups: dict[str, list[Finding]] = {}
    for f in findings:
        if f.source == "rule" and f.severity in {"Critical", "High", "Medium"}:
            groups.setdefault(f.title, []).append(f)
    for title, items in groups.items():
        first = items[0]
        add(f"Resolve: {title[0].lower() + title[1:] if not title.startswith(('HTTP', 'SQL', 'API', 'Python', 'JSX')) else title}", first.severity, list(dict.fromkeys(f.file for f in items))[:8],
            f"Found in {len(items)} place{'s' if len(items) > 1 else ''}: {', '.join(f'{f.file}:{f.line_start}' for f in items[:5])}.",
            first.next_step, first.why_it_matters,
            ["Open each place listed above and confirm that the finding applies.", first.next_step, "Test the affected feature afterwards."], "Easy" if len(items) < 4 else "Medium")
    source = [f for f in scan.files if f.kind == "source" and f.importance]
    if source and not scan.test_files:
        top = [f.path for f in sorted(source, key=lambda f: -f.importance)[:3]]
        add("Add automated tests", "Medium", top, "No test files were found in the project.", "Start with tests for the most important files.",
            "Tests show quickly whether a change breaks existing behaviour.",
            [f"Choose a test framework for {scan.languages[0].name}.", f"Write a first test for {top[0]}.", "Run the tests before each change."], "Medium")
    if not any(PurePosixPath(d).name.lower().startswith("readme") for d in scan.docs):
        add("Add a README", "Low", [], "No README was found.", "Describe what the project does, and how to install and start it.",
            "New developers can get started without asking.", ["Write a short description.", "List the installation steps and required settings.", "Explain how to start the application."], "Easy")
    if any(s.path.rsplit("/", 1)[-1].startswith(".env") and s.reason.startswith("May hold secrets") for s in scan.excluded) \
            and not any(f.path.rsplit("/", 1)[-1] in {".env.example", ".env.sample", ".env.template"} for f in scan.files):
        add("Document the required environment variables", "Low", [], "The project uses a .env file, but there is no example file that lists the variables.",
            "Add a .env.example with variable names and harmless placeholder values.", "Others can configure the project without seeing real secrets.",
            ["Copy .env to .env.example.", "Replace every value with a placeholder.", "Make sure .env is listed in .gitignore."], "Easy")
    return out


def merge(from_model: list[Recommendation], from_rules: list[Recommendation]) -> list[Recommendation]:
    def words(r: Recommendation) -> set[str]:
        return set(re.findall(r"[a-z]{4,}", r.title.lower())) - {"resolve", "improve", "implement", "with", "from"}

    kept = list(from_rules)
    for r in from_model:
        w = words(r)
        if not any(w and len(w & words(k)) >= 0.6 * min(len(w), len(words(k)) or 1) for k in kept):
            kept.append(r)
    return sorted(kept, key=lambda r: (PRIORITIES.index(r.priority), r.source == "rule"))


# ---------- example fixes ----------

def original_code(finding: Finding, files: ProjectFiles, max_lines: int = 70) -> tuple[str, int]:
    """The function around the finding if it is a sensible size, otherwise some lines around it."""
    lines = files.safe(finding.file).splitlines()
    line = min(max(finding.line_start or 1, 1), max(len(lines), 1))
    parsed = files.parsed(finding.file)
    around = parsed.function_at(line) if parsed else None
    if around and around.end - around.start < max_lines:
        start, end = around.start, around.end
    else:
        start, end = max(1, line - 8), min(len(lines), (finding.line_end or line) + 12, line + max_lines)
    return "\n".join(lines[start - 1: end]), start


def suggest_fix(llm: LLM, finding: Finding, files: ProjectFiles, scan: ProjectScan) -> CodeSuggestion:
    original, start = original_code(finding, files)
    suffix = PurePosixPath(finding.file).suffix.lower()
    parsed = files.parsed(finding.file)
    imports = ""
    if parsed:
        lines = files.safe(finding.file).splitlines()
        imports = "\n".join(dict.fromkeys(lines[n - 1] for _, n in parsed.imports if n <= len(lines)))
    technologies = ", ".join(t.name for t in scan.technologies if t.framework or t.group == "Database")
    room = llm.prompt_chars - len(FIX_SYSTEM) - 300
    user = (f"File: {finding.file}\nProject technologies: {technologies or 'none detected'}\n\n"
            f"<problem>\n{finding.title}\n{finding.description}\n{finding.next_step}\nLine: {finding.line_start}\n</problem>\n\n"
            f"<existing_imports>\n{clip(imports, 1200) or '(none)'}\n</existing_imports>\n\n<original>\n{clip(original, room - 2500)}\n</original>\n\nWrite the example fix.")
    reply = llm.generate(FIX_SYSTEM, user, FixReply)
    code = re.sub(r"^\s*```[\w+-]*\n|\n?```\s*$", "", reply.suggested_code).strip("\n")
    notes = _inspect(code, original, suffix)
    return CodeSuggestion(finding_id=finding.id, file=finding.file, problem=f"{finding.title}. {finding.description}", original_code=original, original_start=start,
                          language=suffix.lstrip(".") or "text", suggested_code=code, explanation=reply.explanation.strip(), why_better=reply.why_better.strip(),
                          imports=[i for i in reply.imports if i.lower() not in {"none", "n/a"}], assumptions=reply.assumptions,
                          complete=reply.complete and bool(code), warnings=notes, model=llm.model)


def _inspect(code: str, original: str, suffix: str) -> list[str]:
    """Simple checks on generated code. Python is parsed to find syntax errors; nothing is run."""
    notes = []
    if not code:
        return ["The model gave guidance only, without code."]
    if re.sub(r"\s+", "", code) == re.sub(r"\s+", "", original):
        notes.append("The suggested code is the same as the original, so it does not fix the problem.")
    if suffix == ".py" and _parses(original) and not _parses(code):
        notes.append("The suggested code is not valid Python as written. Use it only as a guide.")
    if suffix in {".js", ".jsx", ".ts", ".tsx"} and not _js_error(original, suffix) and _js_error(code, suffix):
        notes.append("The suggested code may contain a syntax error. Check it before use.")
    if "[REDACTED]" in code:
        notes.append("[REDACTED] stands for a hidden secret. Replace it with a value from your configuration.")
    return notes


def _parses(code: str) -> bool:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            ast.parse(textwrap.dedent(code))
        return True
    except (SyntaxError, ValueError, RecursionError):
        return False


def _js_error(code: str, suffix: str) -> bool:
    parsed = parse(code, suffix)
    return bool(parsed and parsed.tree is not None and parsed.tree.has_error)
