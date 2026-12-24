from pydantic import BaseModel


class Skipped(BaseModel):
    path: str
    reason: str


class ProjectPublic(BaseModel):
    id: str
    name: str
    original_filename: str
    uploaded_at: str
    analysis_status: str | None = None      # status of the latest run, None if never analysed


class Technology(BaseModel):
    name: str
    group: str
    framework: bool = False
    evidence: list[str]                     # where it was found, e.g. "package.json:12"


class LanguageCount(BaseModel):
    name: str
    files: int
    lines: int


class ScannedFile(BaseModel):
    path: str
    size: int
    lines: int
    language: str | None
    kind: str                               # source, test, config, manifest, docs, style, other
    symbols: list[str] = []
    importance: int = 0


class EntryPoint(BaseModel):
    path: str
    reason: str


class ApiRoute(BaseModel):
    method: str
    path: str
    file: str
    line: int


class ImportEdge(BaseModel):
    source: str
    target: str
    line: int


class HttpCall(BaseModel):
    url: str
    file: str
    line: int


class DatabaseUse(BaseModel):
    database: str
    file: str
    line: int


class Folder(BaseModel):
    path: str
    files: int
    role: str | None                        # what the folder's name conventionally means


class ProjectScan(BaseModel):
    """Facts read from the files by code. No model is involved."""
    file_count: int
    folder_count: int
    total_lines: int
    languages: list[LanguageCount]
    technologies: list[Technology]
    entry_points: list[EntryPoint]
    config_files: list[str]
    manifests: list[str]
    docs: list[str]
    database_files: list[str]
    test_files: list[str]
    routes: list[ApiRoute]
    http_calls: list[HttpCall]
    imports: list[ImportEdge]
    database_uses: list[DatabaseUse]
    folders: list[Folder]
    files: list[ScannedFile]
    excluded: list[Skipped]
