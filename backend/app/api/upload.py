from fastapi import APIRouter, File, Form, UploadFile

from app.schemas.project import ProjectPublic
from app.services import upload_service

router = APIRouter(tags=["projects"])


@router.post("/projects", response_model=ProjectPublic, status_code=201)
def upload(file: UploadFile = File(...), name: str = Form("")):
    """Validate and extract a ZIP. Start the analysis separately."""
    return upload_service.create_project(file, name)
