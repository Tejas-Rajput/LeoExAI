import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AnyHttpUrl, BaseModel, Field, StringConstraints

from app.schemas.common import Out, no_nul
from app.schemas.message import MessageOut


class ChatOut(Out):
    id: uuid.UUID
    title: str
    page_url: str
    page_title: str
    tokens_used: int
    updated_at: datetime


class ChatDetail(ChatOut):
    token_limit: int
    messages: list[MessageOut]


class ChatCreate(BaseModel):
    page_url: AnyHttpUrl = Field(max_length=4000)
    page_title: Annotated[str, no_nul] = Field(max_length=500)


class ChatRename(BaseModel):
    title: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200), no_nul
    ]
