from typing import Literal

from pydantic import BaseModel, Field


class ChatSource(BaseModel):
    path: str
    line: int | None = None


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str                           # Markdown for answers
    kind: Literal["files", "model"] = "model"      # answers read from the files by code, or written by the model
    sources: list[ChatSource] = []
    folders: list[str] = []             # folders the exchange was about, so "this folder" can be understood next time
    note: str = ""
    created_at: str = ""


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
