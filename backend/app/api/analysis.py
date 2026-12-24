from fastapi import APIRouter
from fastapi.responses import Response

from app.schemas.analysis import AnalysisResult, AnalysisRun
from app.schemas.findings import Category, Finding, Recommendation, Severity
from app.services import analysis_service as svc
from app.services import report_service

router = APIRouter(prefix="/projects/{project_id}", tags=["analysis"])


@router.post("/analysis", response_model=AnalysisRun, status_code=202)
def start(project_id: str):
    """Queue an analysis and return at once. Poll GET /analysis for progress."""
    return svc.start(project_id)


@router.get("/analysis", response_model=AnalysisRun)
def status(project_id: str):
    return svc.latest_run(project_id)


@router.post("/analysis/cancel", response_model=AnalysisRun)
def cancel(project_id: str):
    return svc.cancel(project_id)


@router.get("/result", response_model=AnalysisResult)
def result(project_id: str):
    """Scan facts, architecture, coverage and limitations of the latest finished analysis."""
    return svc.result(project_id)


@router.get("/findings", response_model=list[Finding])
def findings(project_id: str, severity: Severity | None = None, category: Category | None = None):
    return [f for f in svc.findings(project_id) if severity in (None, f.severity) and category in (None, f.category)]


@router.get("/recommendations", response_model=list[Recommendation])
def recommendations(project_id: str):
    return svc.recommendations(project_id)


@router.get("/report.md")
def report(project_id: str):
    return Response(report_service.markdown(project_id), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{report_service.filename(project_id)}"'})
