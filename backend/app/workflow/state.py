from pathlib import Path
from typing import TypedDict

from app.schemas.analysis import Architecture, Coverage
from app.schemas.findings import CodeSuggestion, Finding, Recommendation
from app.schemas.project import ProjectScan
from app.services.scanner_service import ProjectFiles


class AnalysisState(TypedDict, total=False):
    """What the workflow steps share. Each step reads what earlier steps produced and adds its own part."""
    project_id: str
    project_path: Path
    skipped: list[dict]                  # left out during extraction
    scan: ProjectScan
    files: ProjectFiles                  # cached access to file contents
    architecture: Architecture
    findings: list[Finding]
    coverage: Coverage
    recommendations: list[Recommendation]
    suggestions: list[CodeSuggestion]
    model_down: str                      # set when the model cannot be used; later steps then skip it
    limitations: list[str]
