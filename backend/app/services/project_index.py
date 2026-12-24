"""The scan of recently used projects, kept in memory for the chat. Uploads never change, so it cannot go out of date."""
import threading
from collections import OrderedDict

from app.schemas.project import ProjectScan
from app.services import scanner_service
from app.services.scanner_service import ProjectFiles

KEEP = 3
_cache: OrderedDict[str, tuple[ProjectScan, ProjectFiles]] = OrderedDict()
_lock = threading.Lock()


def load(project_id: str) -> tuple[ProjectScan, ProjectFiles]:
    from app.services import project_service      # imported here because project_service calls forget()

    root, skipped, _ = project_service.files_of(project_id)
    with _lock:
        if project_id not in _cache:
            _cache[project_id] = scanner_service.scan(root, skipped)
            while len(_cache) > KEEP:
                _cache.popitem(last=False)
        _cache.move_to_end(project_id)
        return _cache[project_id]


def forget(project_id: str) -> None:
    with _lock:
        _cache.pop(project_id, None)
