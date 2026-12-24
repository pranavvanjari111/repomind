from typing import Literal

from pydantic import BaseModel

Severity = Literal["Critical", "High", "Medium", "Low", "Informational"]
Priority = Literal["Critical", "High", "Medium", "Low"]
Category = Literal["Bug", "Error handling", "Input validation", "Security", "Performance", "Duplication", "Complexity", "Code quality",
                   "Configuration", "Dependencies", "Incomplete code"]
Kind = Literal["Confirmed defect", "Potential defect", "Security risk", "Code quality", "Needs manual check"]
Level = Literal["High", "Medium", "Low"]
Source = Literal["rule", "model"]       # a deterministic check, or the language model

SEVERITIES: list[str] = ["Critical", "High", "Medium", "Low", "Informational"]


class Finding(BaseModel):
    id: str = ""
    title: str
    severity: Severity
    category: Category
    kind: Kind
    file: str
    line_start: int | None = None
    line_end: int | None = None
    description: str
    why_it_matters: str
    evidence: str = ""                  # code copied from the file, with secrets removed
    confidence: Level
    next_step: str
    source: Source


class Recommendation(BaseModel):
    id: str = ""
    title: str
    priority: Priority
    related: list[str] = []             # files or folders that exist in the project
    current_situation: str
    improvement: str
    reason: str
    steps: list[str]
    complexity: Literal["Easy", "Medium", "Hard"]
    source: Source


class CodeSuggestion(BaseModel):
    finding_id: str
    file: str
    problem: str
    original_code: str
    original_start: int | None = None
    language: str
    suggested_code: str = ""
    explanation: str
    why_better: str = ""
    imports: list[str] = []
    assumptions: list[str] = []
    complete: bool = True               # False: guidance or a partial example only
    warnings: list[str] = []            # problems RepoMind noticed in the generated code
    model: str = ""
