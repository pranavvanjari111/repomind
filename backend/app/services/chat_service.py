"""Questions and answers about one project. Answers are sent as they are written and stored when they end."""
import json
import logging
import threading
from typing import Iterator

from app.agents import chat_agent
from app.agents.llm import LLMError
from app.core.database import connect, now
from app.schemas.chat import ChatMessage
from app.services import analysis_service, file_answers, project_index, project_service
from app.utils.security import ProjectError

log = logging.getLogger(__name__)
MAX_HISTORY = 200
_model_slots = threading.BoundedSemaphore(2)       # answers written at the same time; a local model cannot do more


def history(project_id: str) -> list[ChatMessage]:
    project_service.row(project_id)
    with connect() as c:
        rows = c.execute("SELECT data FROM chat_messages WHERE project_id = ? ORDER BY id DESC LIMIT ?", (project_id, MAX_HISTORY)).fetchall()
    return [ChatMessage.model_validate_json(r["data"]) for r in reversed(rows)]


def clear(project_id: str) -> None:
    project_service.row(project_id)
    with connect() as c:
        c.execute("DELETE FROM chat_messages WHERE project_id = ?", (project_id,))


def _store(project_id: str, *messages: ChatMessage) -> None:
    with connect() as c:
        if c.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone():      # it may have been deleted meanwhile
            c.executemany("INSERT INTO chat_messages (project_id, data) VALUES (?, ?)", [(project_id, m.model_dump_json()) for m in messages])


def ask(project_id: str, question: str) -> Iterator[str]:
    """Check the request now, so problems get a proper HTTP status, and return the answer as lines of JSON."""
    question = question.strip()
    if not question:
        raise ProjectError("Write a question first", 422)
    past = history(project_id)
    scan, files = project_index.load(project_id)
    return _events(project_id, question, past, scan, files)


def _line(kind: str, **data) -> str:
    return json.dumps({"type": kind, **data}, ensure_ascii=False) + "\n"


def _events(project_id, question, past, scan, files) -> Iterator[str]:
    asked = ChatMessage(role="user", text=question, created_at=now())
    previous = next((m for m in reversed(past) if m.role == "assistant"), None)
    try:
        targets = file_answers.understand(question, scan, files, previous)
        if direct := file_answers.answer(question, scan, files, targets):
            direct.created_at = now()
            _store(project_id, asked, direct)
            yield _line("done", message=direct.model_dump())
            return
        if not _model_slots.acquire(timeout=20):
            yield _line("error", detail="The model is busy with other questions. Try again in a moment.")
            return
        try:
            yield from _from_model(project_id, asked, past, scan, files, targets)
        finally:
            _model_slots.release()
    except LLMError as exc:
        yield _line("error", detail=f"{exc} Questions such as “where is main.py” or “show the code of main.py” still work.")
    except Exception:
        log.exception("Chat failed")
        yield _line("error", detail="The question could not be answered because of an unexpected error.")


def _from_model(project_id, asked: ChatMessage, past, scan, files, targets) -> Iterator[str]:
    try:
        findings = analysis_service.findings(project_id)
    except ProjectError:
        findings = []
    llm, text, finished = analysis_service.get_llm(), "", False
    reply = ChatMessage(role="assistant", text="", kind="model", folders=targets.folders[:3])
    try:
        messages, reply.sources = chat_agent.prepare(llm, asked.text, scan, files, targets, past, findings)
        yield _line("start", sources=[s.model_dump() for s in reply.sources])
        for piece in llm.stream(messages):
            text += piece
            yield _line("text", text=piece)
        if not text.strip():
            raise LLMError("The model gave an empty answer. Try asking in another way.")
        finished = True
    finally:                                 # also reached when the reader leaves or presses Stop
        llm.close()
        if text.strip():
            reply.text, reply.created_at = text.strip(), now()
            unknown = chat_agent.invented_paths(text, asked.text, files)
            notes = [] if finished else ["This answer was stopped before it was complete."]
            if unknown:
                notes.append(f"Not in your project: {', '.join(unknown)}. The model either proposes a new file or made a mistake.")
            reply.note = " ".join(notes)
            _store(project_id, asked, reply)
    yield _line("done", message=reply.model_dump())
