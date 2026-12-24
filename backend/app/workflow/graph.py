"""The analysis workflow: scan -> Architecture Analyst -> Code Analyst -> Improvement Advisor -> report.

Steps run one after another on one shared state. If the model fails, the factual results are kept and the step is
reported as partial, so nothing is presented as finished when it was not.
"""
import logging
import uuid
from typing import Callable

from langgraph.graph import END, StateGraph

from app.agents import architecture_agent, code_analyst, improvement_advisor
from app.agents.llm import LLM, LLMError, LLMUnavailable
from app.core.config import get_settings
from app.schemas.analysis import Architecture
from app.services import architecture_map, scanner_service, static_checks
from app.workflow.state import AnalysisState

log = logging.getLogger(__name__)


class Cancelled(Exception):
    pass


class Workflow:
    def __init__(self, llm: LLM, progress: Callable[[str, str, str], None], cancelled: Callable[[], bool]):
        self.llm, self.progress, self.cancelled = llm, progress, cancelled

    def run(self, state: AnalysisState) -> AnalysisState:
        graph = StateGraph(AnalysisState)
        steps = [("scan", self.scan), ("architect", self.architect), ("analyse", self.analyse), ("advise", self.advise), ("report", self.report)]
        for name, step in steps:
            graph.add_node(name, step)
        graph.set_entry_point("scan")
        for (a, _), (b, _) in zip(steps, steps[1:]):
            graph.add_edge(a, b)
        graph.add_edge("report", END)
        return graph.compile().invoke(state)

    def _start(self, stage: str, detail: str = "") -> None:
        if self.cancelled():
            raise Cancelled()
        self.progress(stage, "running", detail)

    # ---------- steps ----------

    def scan(self, s: AnalysisState) -> AnalysisState:
        self._start("scan")
        scan, files = scanner_service.scan(s["project_path"], s.get("skipped", []))
        self.progress("scan", "done", f"{scan.file_count} files, {len(scan.technologies)} technologies found")
        return {"scan": scan, "files": files, "limitations": []}

    def architect(self, s: AnalysisState) -> AnalysisState:
        self._start("architecture", "Mapping modules")
        links, diagram, note = architecture_map.build(s["scan"])
        architecture = Architecture()
        limits, down, problems = list(s["limitations"]), "", []
        try:
            self.llm.check()
            self._start("architecture", "The model is reading the most important files")
            architecture = architecture_agent.explain(self.llm, s["scan"], s["files"])
        except LLMError as exc:
            problems.append(str(exc))
            down = str(exc) if isinstance(exc, LLMUnavailable) else ""
        if not down:
            self._start("architecture", "Identifying the main components")
            try:
                architecture.components, architecture.folders = architecture_agent.components(self.llm, s["scan"])
            except LLMError as exc:
                problems.append(str(exc))
                down = str(exc) if isinstance(exc, LLMUnavailable) else ""
        architecture.links, architecture.diagram, architecture.diagram_note = links, diagram, note
        if problems:
            limits.append(f"The architecture explanation is incomplete. {problems[0]}")
        self.progress("architecture", "partial" if problems else "done", problems[0] if problems else f"Main components identified: {len(architecture.components)}")
        return {"architecture": architecture, "limitations": limits, "model_down": down}

    def analyse(self, s: AnalysisState) -> AnalysisState:
        self._start("code", "Running rule-based checks")
        settings = get_settings()
        findings, checked = static_checks.run_checks(s["scan"], s["files"])
        limits, down = list(s["limitations"]), s.get("model_down", "")
        chunk_size = min(9000, self.llm.prompt_chars - len(code_analyst.SYSTEM) - 1200)
        chunks, coverage = code_analyst.plan_review(s["scan"], s["files"], chunk_size, settings.max_review_chunks, settings.max_chunks_per_file)
        coverage.rule_checked = checked
        failed: dict[str, str] = {}
        from_model = []
        for n, chunk in enumerate(chunks, 1):
            if down:
                failed.setdefault(chunk.path, down)
                continue
            self._start("code", f"The model is reviewing {chunk.path} (part {n} of {len(chunks)})")
            try:
                kept, dropped = code_analyst.review(self.llm, chunk, s["files"], findings)
                from_model += kept
                coverage.discarded_findings += dropped
            except LLMError as exc:
                failed[chunk.path] = str(exc)
                down = str(exc) if isinstance(exc, LLMUnavailable) else ""
        if failed:
            coverage.model_reviewed = [c for c in coverage.model_reviewed if c.path not in failed]
            coverage.not_reviewed = [scanner_service.Skipped(path=p, reason=f"The model review did not finish: {why}") for p, why in failed.items()] + coverage.not_reviewed
            limits.append(f"The model did not finish reviewing {len(failed)} file{'s' if len(failed) > 1 else ''}; rule-based checks still covered them.")
        partly = [c for c in coverage.model_reviewed if c.reviewed_lines < c.lines]
        if partly:
            limits.append(f"Only the first part of these files was reviewed by the model: {', '.join(f'{c.path} ({c.reviewed_lines} of {c.lines} lines)' for c in partly[:6])}.")
        outside = [x for x in coverage.not_reviewed if x.reason.startswith("Outside")]
        if outside:
            limits.append(f"{len(outside)} less important source files were checked by rules but not read by the model.")
        structural = sum(x.reason.startswith("Deep") for x in coverage.not_reviewed)
        if structural:
            limits.append(f"{structural} files in other languages were analysed for structure only. Deep analysis covers Python, JavaScript and TypeScript.")
        findings = code_analyst.consolidate(findings + from_model)
        for f in findings:
            f.id = uuid.uuid4().hex
        self.progress("code", "partial" if failed else "done", next(iter(failed.values())) if failed else f"Findings: {len(findings)}")
        return {"findings": findings, "coverage": coverage, "limitations": limits, "model_down": down}

    def advise(self, s: AnalysisState) -> AnalysisState:
        self._start("advice")
        limits, down, problem = list(s["limitations"]), s.get("model_down", ""), ""
        from_model, suggestions = [], []
        if not down:
            try:
                from_model = improvement_advisor.advise(self.llm, s["scan"], s["architecture"], s["findings"])
            except LLMError as exc:
                problem = str(exc)
                down = problem if isinstance(exc, LLMUnavailable) else ""
        recommendations = improvement_advisor.merge(from_model, improvement_advisor.rule_recommendations(s["scan"], s["findings"]))
        for r in recommendations:
            r.id = uuid.uuid4().hex
        worth_fixing = [f for f in s["findings"] if f.severity in {"Critical", "High", "Medium"} and s["files"].parsed(f.file)]
        for n, f in enumerate(worth_fixing[: get_settings().auto_suggestions], 1):
            if down:
                break
            self._start("advice", f"Drafting example fix {n} for {f.file}")
            try:
                suggestions.append(improvement_advisor.suggest_fix(self.llm, f, s["files"], s["scan"]))
            except LLMError as exc:
                problem = problem or f"An example fix could not be drafted. {exc}"
                down = str(exc) if isinstance(exc, LLMUnavailable) else ""
        problem = problem or down
        if problem:
            limits.append(f"Recommendations or example fixes are incomplete. {problem}")
        self.progress("advice", "partial" if problem else "done", problem or f"Recommendations: {len(recommendations)}, example fixes: {len(suggestions)}")
        return {"recommendations": recommendations, "suggestions": suggestions, "limitations": limits, "model_down": down}

    def report(self, s: AnalysisState) -> AnalysisState:
        self._start("report")
        limits = ["This is static analysis. The project was not run, so findings describe what the code appears to do."]
        if any(f.source == "model" for f in s["findings"]) or s["architecture"].written_by_model:
            limits.append("Explanations and findings marked “AI” were written by a local language model and can be wrong. Check them against the code.")
        dropped = s["coverage"].discarded_findings
        if dropped:
            limits.append(f"{dropped} AI finding{'s were' if dropped > 1 else ' was'} discarded because the quoted code was not in the file.")
        return {"limitations": limits + s["limitations"]}
