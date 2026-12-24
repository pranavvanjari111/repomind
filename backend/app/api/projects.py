from fastapi import APIRouter

from app.schemas.project import ProjectPublic
from app.services import project_service
from app.utils import file_utils

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectPublic])
def list_projects():
    return project_service.list_all()


@router.get("/{project_id}", response_model=ProjectPublic)
def get_project(project_id: str):
    return project_service.get(project_id)


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: str):
    """Delete the extracted files and all results. This cannot be undone."""
    project_service.delete(project_id)


@router.get("/{project_id}/tree")
def tree(project_id: str):
    return file_utils.tree(project_service.files_of(project_id)[0])


@router.get("/{project_id}/file")
def file(project_id: str, path: str):
    return file_utils.view_file(project_service.files_of(project_id)[0], path)
