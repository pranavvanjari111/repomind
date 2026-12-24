from fastapi import APIRouter

from app.core.streaming import GuardedStream
from app.schemas.chat import ChatMessage, Question
from app.services import chat_service

router = APIRouter(prefix="/projects/{project_id}/chat", tags=["chat"])


@router.get("", response_model=list[ChatMessage])
def history(project_id: str):
    return chat_service.history(project_id)


@router.post("")
def ask(project_id: str, body: Question):
    """Answer a question. The reply is one JSON object per line: `start`, `text` pieces, then `done` or `error`."""
    return GuardedStream(chat_service.ask(project_id, body.question), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"})


@router.delete("", status_code=204)
def clear(project_id: str):
    chat_service.clear(project_id)
