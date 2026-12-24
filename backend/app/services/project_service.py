"""Stored projects: list, look up, delete."""
import json

from app.core.database import connect
from app.schemas.project import ProjectPublic
from app.services import project_index
from app.utils.security import ProjectError, project_dir, remove_tree, source_dir

_SELECT = """SELECT p.*, (SELECT status FROM analysis_runs r WHERE r.project_id = p.id ORDER BY started_at DESC LIMIT 1) AS analysis_status
             FROM projects p"""


def _public(row) -> ProjectPublic:
    return ProjectPublic(id=row["id"], name=row["project_name"], original_filename=row["original_filename"], uploaded_at=row["uploaded_at"],
                         analysis_status=row["analysis_status"])


def list_all() -> list[ProjectPublic]:
    with connect() as c:
        return [_public(r) for r in c.execute(f"{_SELECT} ORDER BY p.uploaded_at DESC")]


def row(project_id: str) -> dict:
    with connect() as c:
        found = c.execute(f"{_SELECT} WHERE p.id = ?", (project_id,)).fetchone()
    if not found:
        raise ProjectError("Project not found", 404)
    return dict(found)


def get(project_id: str) -> ProjectPublic:
    return _public(row(project_id))


def files_of(project_id: str):
    """The project's folder and what was left out of it. Raises if the files are gone."""
    data, root = row(project_id), source_dir(project_id)
    if not root.is_dir():
        raise ProjectError("The project's files are missing from storage. Upload the ZIP again.", 409)
    return root, json.loads(data["skipped"]), data["fingerprint"]


def delete(project_id: str) -> None:
    """Remove the extracted files and every stored result."""
    if row(project_id)["analysis_status"] in {"queued", "running"}:
        raise ProjectError("Stop the running analysis before deleting this project", 409)
    remove_tree(project_dir(project_id))
    project_index.forget(project_id)
    with connect() as c:
        c.execute("DELETE FROM projects WHERE id = ?", (project_id,))
