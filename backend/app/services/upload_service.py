"""Turns an uploaded ZIP into a stored project. A rejected upload leaves nothing behind."""
import logging
import uuid
from pathlib import Path

from fastapi import UploadFile

from app.core.config import get_settings
from app.core.database import connect, dumps, now
from app.schemas.project import ProjectPublic
from app.services import project_service
from app.services.extraction_service import extract
from app.utils.file_utils import fingerprint
from app.utils.security import ProjectError, project_dir, remove_tree, source_dir

log = logging.getLogger(__name__)


def create_project(upload: UploadFile, name: str) -> ProjectPublic:
    filename = (upload.filename or "").replace("\\", "/").rsplit("/", 1)[-1][:200]
    if not filename.lower().endswith(".zip"):
        raise ProjectError("Upload a .zip file")
    project_id = uuid.uuid4().hex
    root, limit = project_dir(project_id), get_settings().max_upload_size_mb * 1024 * 1024
    try:
        root.mkdir(parents=True)
        archive, size = root / "upload.zip", 0
        with open(archive, "wb") as out:
            while chunk := upload.file.read(1024 * 1024):
                size += len(chunk)
                if size > limit:
                    raise ProjectError(f"The upload is larger than {get_settings().max_upload_size_mb} MB", 413)
                out.write(chunk)
        skipped = extract(archive, source_dir(project_id))
        archive.unlink()
        with connect() as c:
            c.execute("INSERT INTO projects (id, project_name, original_filename, uploaded_at, fingerprint, skipped) VALUES (?, ?, ?, ?, ?, ?)",
                      (project_id, (name.strip() or Path(filename).stem.strip() or "project")[:100], filename, now(),
                       fingerprint(source_dir(project_id)), dumps(skipped)))
    except Exception as exc:
        remove_tree(root)
        if isinstance(exc, ProjectError):
            raise
        log.exception("Upload failed")
        raise ProjectError("The upload could not be processed", 500) from exc
    return project_service.get(project_id)
