from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import Out, no_nul

MAX_PAGE_CHARS = 1_000_000

Action = Literal["ask", "summarize", "retry"]
Kind = Literal["question", "summary"]
Clean = Annotated[str, no_nul]


class Citation(BaseModel):
    number: int
    quote: str


class MessageOut(Out):
    id: int
    role: Literal["user", "assistant"]
    kind: Kind
    status: Literal["complete", "stopped", "failed"]
    content: str
    citations: list[Citation]
    notice: str | None
    model: str | None
    created_at: datetime


class PageIn(BaseModel):
    url: str = Field(max_length=4000)
    title: Clean = Field(max_length=500)
    text: Clean = Field(min_length=1, max_length=MAX_PAGE_CHARS)


class AskRequest(BaseModel):
    action: Action
    text: Clean = Field(default="", max_length=8_000)
    page: PageIn

    @model_validator(mode="after")
    def question_needs_text(self) -> "AskRequest":
        self.text = self.text.strip()
        if self.action == "ask" and not self.text:
            raise ValueError("a question needs text")
        return self
