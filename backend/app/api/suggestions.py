from fastapi import APIRouter

from app.schemas.findings import CodeSuggestion
from app.services import analysis_service as svc

router = APIRouter(tags=["suggestions"])


@router.get("/projects/{project_id}/suggestions", response_model=list[CodeSuggestion])
def list_suggestions(project_id: str):
    return svc.suggestions(project_id)


@router.post("/findings/{finding_id}/suggestion", response_model=CodeSuggestion)
def suggest(finding_id: str, regenerate: bool = False):
    """Draft an example fix. It is only shown, never applied. Answers when the model has finished."""
    return svc.suggestion_for(finding_id, regenerate)
