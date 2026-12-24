from typing import Literal

from pydantic import BaseModel

from app.schemas.project import ProjectScan, Skipped

StageStatus = Literal["pending", "running", "done", "partial", "failed", "skipped"]
RunStatus = Literal["queued", "running", "completed", "partial", "failed", "cancelled"]
STAGES = [("scan", "Scanning project"), ("architecture", "Architecture analysis"), ("code", "Code analysis"),
          ("advice", "Generating recommendations"), ("report", "Consolidating report")]


class Stage(BaseModel):
    key: str
    label: str
    status: StageStatus = "pending"
    detail: str = ""


class Component(BaseModel):
    name: str
    responsibility: str
    files: list[str]


class FolderNote(BaseModel):
    path: str
    explanation: str


class ModuleLink(BaseModel):
    source: str
    target: str
    kind: Literal["imports", "http", "database"]
    count: int
    example: str                        # file:line that shows the link


class Architecture(BaseModel):
    """`links` and `diagram` come from the code. The written explanation comes from the model."""
    written_by_model: bool = False
    overview: str = ""
    description: str = ""
    components: list[Component] = []
    folders: list[FolderNote] = []
    flow: list[str] = []
    unknowns: list[str] = []
    links: list[ModuleLink] = []
    diagram: str | None = None
    diagram_note: str = ""


class FileCoverage(BaseModel):
    path: str
    lines: int
    reviewed_lines: int                 # lines the model read


class Coverage(BaseModel):
    rule_checked: list[str] = []
    model_reviewed: list[FileCoverage] = []
    not_reviewed: list[Skipped] = []    # source files the model did not read, and why
    discarded_findings: int = 0         # model claims dropped because their evidence was not in the file


class AnalysisResult(BaseModel):
    scan: ProjectScan
    architecture: Architecture
    coverage: Coverage
    limitations: list[str]
    source_unchanged: bool


class AnalysisRun(BaseModel):
    id: str
    project_id: str
    status: RunStatus
    model: str
    stages: list[Stage]
    error: str | None = None
    started_at: str
    completed_at: str | None = None
