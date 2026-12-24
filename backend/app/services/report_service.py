"""The final report as Markdown, assembled from stored results. No model is involved."""
import re

from app.schemas.findings import SEVERITIES
from app.services import analysis_service, project_service

AI = " *(AI)*"


def _fence(code: str, language: str = "") -> str:
    """A code block that cannot be closed early by backticks inside the code."""
    ticks = "`" * max(3, max((len(m) for m in re.findall(r"`+", code)), default=0) + 1)
    return f"{ticks}{language}\n{code}\n{ticks}"


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def filename(project_id: str) -> str:
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", project_service.get(project_id).name).strip("-.") or "project"
    return f"{name}-repomind-report.md"


def markdown(project_id: str) -> str:
    project, run = project_service.get(project_id), analysis_service.latest_run(project_id)
    result = analysis_service.result(project_id)
    scan, arch, cover = result.scan, result.architecture, result.coverage
    findings, advice = analysis_service.findings(project_id), analysis_service.recommendations(project_id)
    fixes = analysis_service.suggestions(project_id)
    out = [f"# RepoMind report: {project.name}", f"Uploaded {project.uploaded_at[:10]} as `{project.original_filename}`. Model: `{run.model}`. "
           "Text marked *(AI)* was written by the model; everything else was read from the files by code.", "## Project overview"]
    out.append(arch.overview + AI if arch.overview else "The model did not provide an overview.")
    out.append(f"- Files scanned: {scan.file_count}\n- Source files read by the model: {len(cover.model_reviewed)}\n"
               f"- Files checked by rules: {len(cover.rule_checked)}\n- Findings: {len(findings)}\n- Recommendations: {len(advice)}")

    out.append("## Technology stack")
    out.append("| Technology | Type | Evidence |\n|---|---|---|\n" + "\n".join(f"| {_cell(t.name)} | {t.group} | {_cell(', '.join(t.evidence[:3]))} |" for t in scan.technologies)
               if scan.technologies else "No known technologies were detected.")

    out.append("## Architecture")
    if arch.description:
        out.append(arch.description + AI)
    if arch.components:
        out.append("### Main components" + AI + "\n\n" + "\n".join(f"- **{c.name}**: {c.responsibility} ({', '.join(f'`{f}`' for f in c.files)})" for c in arch.components))
    if arch.flow:
        out.append("### How it runs" + AI + "\n\n" + "\n".join(f"{n}. {step}" for n, step in enumerate(arch.flow, 1)))
    if arch.diagram:
        out.append(f"### Module diagram\n\n{arch.diagram_note}\n\n{_fence(arch.diagram, 'mermaid')}")
    else:
        out.append(arch.diagram_note)
    if scan.routes:
        out.append("### API routes\n\nPaths as written in each file; prefixes added elsewhere are not included.\n\n" + "\n".join(f"- `{r.method} {r.path}` ({r.file}:{r.line})" for r in scan.routes[:60]))
    if arch.unknowns:
        out.append("### Could not be determined" + AI + "\n\n" + "\n".join(f"- {u}" for u in arch.unknowns))

    out.append("## Project structure")
    notes = {f.path: f.explanation for f in arch.folders}
    rows = [f"- `{d.path}/` ({d.files} files)" + (f": {notes[d.path]}{AI}" if d.path in notes else f": {d.role} (by name)" if d.role else "")
            for d in scan.folders if d.path.count("/") < 3][:60]
    out.append("\n".join(rows) or "All files are in the project root.")
    if scan.entry_points:
        out.append("Entry points: " + ", ".join(f"`{e.path}`" for e in scan.entry_points))

    out.append("## Findings")
    if not findings:
        out.append("No problems were found. This does not prove that there are none.")
    for severity in SEVERITIES:
        for f in (f for f in findings if f.severity == severity):
            where = f"{f.file}:{f.line_start}" if f.line_start else f.file
            out.append(f"### {severity}: {f.title}{AI if f.source == 'model' else ''}\n\n`{where}` · {f.category} · {f.kind} · Confidence: {f.confidence}\n\n{f.description}\n\n"
                       f"**Why it matters:** {f.why_it_matters}\n\n**Next step:** {f.next_step}" + (f"\n\n{_fence(f.evidence)}" if f.evidence else ""))

    out.append("## Recommendations")
    for r in advice:
        related = f"\n\nRelated: {', '.join(f'`{p}`' for p in r.related)}" if r.related else ""
        steps = "\n".join(f"{n}. {s}" for n, s in enumerate(r.steps, 1))
        out.append(f"### {r.priority}: {r.title}{AI if r.source == 'model' else ''}\n\n**Now:** {r.current_situation}\n\n**Improvement:** {r.improvement}\n\n**Why:** {r.reason}\n\n{steps}\n\nEffort: {r.complexity}{related}")
    if not advice:
        out.append("No recommendations.")

    out.append("## Suggested fixes" + AI)
    out.append("These are examples to review and apply by hand. RepoMind has not changed or tested any code." if fixes else "No example fixes were generated.")
    for x in fixes:
        parts = [f"### {x.file}", x.problem, "Original:", _fence(x.original_code, x.language)]
        if x.suggested_code:
            parts += ["Suggested:" if x.complete else "Partial example:", _fence(x.suggested_code, x.language)]
        parts += [x.explanation, x.why_better] + ([f"Needs: {', '.join(x.imports)}"] if x.imports else [])
        parts += ["\n".join(f"- {a}" for a in x.assumptions)] + [f"**Check:** {w}" for w in x.warnings]
        out.append("\n\n".join(p for p in parts if p))

    out.append("## Limits of this analysis")
    out.append("\n".join(f"- {x}" for x in result.limitations))
    if scan.excluded:
        out.append("### Not analysed\n\n" + "\n".join(f"- `{x.path}`: {x.reason}" for x in scan.excluded[:80]) + (f"\n- …and {len(scan.excluded) - 80} more" if len(scan.excluded) > 80 else ""))
    if cover.not_reviewed:
        out.append("### Not read by the model\n\n" + "\n".join(f"- `{x.path}`: {x.reason}" for x in cover.not_reviewed[:80]) + (f"\n- …and {len(cover.not_reviewed) - 80} more" if len(cover.not_reviewed) > 80 else ""))
    return "\n\n".join(out) + "\n"
