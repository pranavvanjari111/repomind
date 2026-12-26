"""Starts analyses in the background, records their progress and gives access to the stored results."""
import json
import logging
import threading
import time
import uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from app.agents.improvement_advisor import suggest_fix
from app.agents.llm import LLMError, OllamaLLM
from app.core.config import get_settings
from app.core.database import connect, dumps, now
from app.schemas.analysis import STAGES, AnalysisResult, AnalysisRun, Stage
from app.schemas.findings import CodeSuggestion, Finding, Recommendation
from app.services import project_service
from app.services.scanner_service import ProjectFiles
from app.utils.file_utils import fingerprint
from app.utils.security import ProjectError, walk
from app.workflow.graph import Cancelled, Workflow

log = logging.getLogger(__name__)

_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="analysis")   # one at a time: a local model cannot do more
_cancelled: set[str] = set()
_start_lock = threading.Lock()
_fix_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)


def get_llm() -> OllamaLLM:
    s = get_settings()
    return OllamaLLM(s.llm_model, s.ollama_base_url, s.ollama_num_ctx, s.llm_max_output_tokens, s.llm_timeout_seconds, s.ollama_api_key)


_model_state: tuple[tuple, float, str | None] | None = None      # (settings, time, problem)
_model_state_lock = threading.Lock()


def model_problem() -> str | None:
    """Why the model cannot be used, or None. Remembered for a few seconds, because anyone may ask for the health state."""
    global _model_state
    s = get_settings()
    key = (s.ollama_base_url, s.llm_model)
    with _model_state_lock:
        if _model_state and _model_state[0] == key and time.monotonic() - _model_state[1] < 10:
            return _model_state[2]
        llm = get_llm()
        try:
            llm.check()
            problem = None
        except LLMError as exc:
            problem = str(exc)
        finally:
            llm.close()
        _model_state = (key, time.monotonic(), problem)
        return problem


# ---------- runs ----------

def _run(row) -> AnalysisRun:
    return AnalysisRun(**{k: row[k] for k in ("id", "project_id", "status", "model", "error", "started_at", "completed_at")}, stages=json.loads(row["stages"]))


def latest_run(project_id: str) -> AnalysisRun:
    project_service.row(project_id)
    with connect() as c:
        row = c.execute("SELECT * FROM analysis_runs WHERE project_id = ? ORDER BY started_at DESC LIMIT 1", (project_id,)).fetchone()
    if not row:
        raise ProjectError("This project has not been analysed yet", 404)
    return _run(row)


def start(project_id: str) -> AnalysisRun:
    project_service.files_of(project_id)
    with _start_lock:
        if project_service.row(project_id)["analysis_status"] in {"queued", "running"}:
            raise ProjectError("This project is already being analysed", 409)
        run_id = uuid.uuid4().hex
        stages = [Stage(key=k, label=label).model_dump() for k, label in STAGES]
        with connect() as c:
            c.execute("INSERT INTO analysis_runs (id, project_id, status, stages, model, started_at) VALUES (?, ?, 'queued', ?, ?, ?)",
                      (run_id, project_id, dumps(stages), get_settings().llm_model, now()))
    _worker.submit(_execute, run_id, project_id)
    return latest_run(project_id)


def cancel(project_id: str) -> AnalysisRun:
    """Stops before the next step. A model reply that is already being written has to finish first."""
    run = latest_run(project_id)
    if run.status not in {"queued", "running"}:
        raise ProjectError("No analysis is running", 409)
    _cancelled.add(run.id)
    return run


def recover_interrupted() -> None:
    """After a restart, runs that were in progress can never finish."""
    with connect() as c:
        c.execute("UPDATE analysis_runs SET status = 'failed', error = ?, completed_at = ? WHERE status IN ('queued', 'running')",
                  ("RepoMind was restarted during this analysis. Start it again.", now()))


def _execute(run_id: str, project_id: str) -> None:
    stages = {k: Stage(key=k, label=label) for k, label in STAGES}

    def save(status: str, error: str | None = None, finished: bool = False) -> None:
        with connect() as c:
            c.execute("UPDATE analysis_runs SET status = ?, stages = ?, error = ?, completed_at = ? WHERE id = ?",
                      (status, dumps([s.model_dump() for s in stages.values()]), error, now() if finished else None, run_id))

    def progress(stage: str, status: str, detail: str) -> None:
        stages[stage].status, stages[stage].detail = status, detail
        save("running")

    def stop(status: str, error: str) -> None:
        for s in stages.values():
            s.status = {"running": "failed" if status == "failed" else "skipped", "pending": "skipped"}.get(s.status, s.status)
        save(status, error, finished=True)

    llm = get_llm()
    try:
        root, skipped, original = project_service.files_of(project_id)
        state = Workflow(llm, progress, lambda: run_id in _cancelled).run({"project_id": project_id, "project_path": root, "skipped": skipped})
        result = AnalysisResult(scan=state["scan"], architecture=state["architecture"], coverage=state["coverage"], limitations=state["limitations"],
                                source_unchanged=fingerprint(root) == original)
        stages["report"].status, stages["report"].detail = "done", ""
        with connect() as c:
            c.execute("UPDATE analysis_runs SET result = ? WHERE id = ?", (result.model_dump_json(), run_id))
            c.executemany("INSERT INTO findings (id, analysis_id, position, data) VALUES (?, ?, ?, ?)",
                          [(f.id, run_id, n, f.model_dump_json()) for n, f in enumerate(state["findings"])])
            c.executemany("INSERT INTO recommendations (id, analysis_id, position, data) VALUES (?, ?, ?, ?)",
                          [(r.id, run_id, n, r.model_dump_json()) for n, r in enumerate(state["recommendations"])])
            c.executemany("INSERT INTO code_suggestions (finding_id, data) VALUES (?, ?)", [(x.finding_id, x.model_dump_json()) for x in state["suggestions"]])
        save("partial" if any(s.status == "partial" for s in stages.values()) else "completed", finished=True)
    except Cancelled:
        stop("cancelled", "The analysis was stopped.")
    except ProjectError as exc:
        stop("failed", exc.message)
    except Exception:
        log.exception("Analysis %s failed", run_id)
        stop("failed", "The analysis stopped because of an unexpected error. See the backend log for details.")
    finally:
        _cancelled.discard(run_id)
        llm.close()


# ---------- results ----------

def _latest_result(project_id: str) -> tuple[str, AnalysisResult]:
    project_service.row(project_id)
    with connect() as c:
        row = c.execute("SELECT id, result FROM analysis_runs WHERE project_id = ? AND result IS NOT NULL ORDER BY started_at DESC LIMIT 1", (project_id,)).fetchone()
    if not row:
        raise ProjectError("No finished analysis is available for this project", 404)
    return row["id"], AnalysisResult.model_validate_json(row["result"])


def result(project_id: str) -> AnalysisResult:
    return _latest_result(project_id)[1]


def findings(project_id: str) -> list[Finding]:
    run_id, _ = _latest_result(project_id)
    with connect() as c:
        return [Finding.model_validate_json(r["data"]) for r in c.execute("SELECT data FROM findings WHERE analysis_id = ? ORDER BY position", (run_id,))]


def recommendations(project_id: str) -> list[Recommendation]:
    run_id, _ = _latest_result(project_id)
    with connect() as c:
        return [Recommendation.model_validate_json(r["data"]) for r in c.execute("SELECT data FROM recommendations WHERE analysis_id = ? ORDER BY position", (run_id,))]


def suggestions(project_id: str) -> list[CodeSuggestion]:
    run_id, _ = _latest_result(project_id)
    with connect() as c:
        return [CodeSuggestion.model_validate_json(r["data"]) for r in c.execute(
            "SELECT s.data FROM code_suggestions s JOIN findings f ON f.id = s.finding_id WHERE f.analysis_id = ? ORDER BY f.position", (run_id,))]


def _stored_suggestion(finding_id: str) -> CodeSuggestion | None:
    with connect() as c:
        row = c.execute("SELECT data FROM code_suggestions WHERE finding_id = ?", (finding_id,)).fetchone()
    return CodeSuggestion.model_validate_json(row["data"]) if row else None


def suggestion_for(finding_id: str, regenerate: bool) -> CodeSuggestion:
    """Return the example fix for a finding, asking the model only when there is none yet (or a new one is wanted)."""
    with connect() as c:
        row = c.execute("SELECT f.data, r.project_id, r.result FROM findings f JOIN analysis_runs r ON r.id = f.analysis_id WHERE f.id = ?", (finding_id,)).fetchone()
    if not row:
        raise ProjectError("Finding not found", 404)
    with _fix_locks[finding_id]:
        if not regenerate and (existing := _stored_suggestion(finding_id)):
            return existing
        root, _, _ = project_service.files_of(row["project_id"])
        files = ProjectFiles(root)
        files.paths = {rel: full for full, rel in walk(root)}
        finding = Finding.model_validate_json(row["data"])
        if finding.file not in files:
            raise ProjectError("The file of this finding is missing from storage", 409)
        llm = get_llm()
        try:
            suggestion = suggest_fix(llm, finding, files, AnalysisResult.model_validate_json(row["result"]).scan)
        except LLMError as exc:
            raise ProjectError(str(exc), 503) from exc
        finally:
            llm.close()
        with connect() as c:
            c.execute("INSERT OR REPLACE INTO code_suggestions (finding_id, data) VALUES (?, ?)", (finding_id, suggestion.model_dump_json()))
        return suggestion
