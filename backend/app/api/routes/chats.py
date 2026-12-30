import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import Chats
from app.models import Chat
from app.schemas.chat import ChatCreate, ChatDetail, ChatOut, ChatRename

router = APIRouter(prefix="/chats", tags=["chats"])


@router.get("", response_model=list[ChatOut])
async def list_chats(chats: Chats, q: Annotated[str, Query(max_length=200)] = "") -> list[Chat]:
    return await chats.search(q)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_chat(body: ChatCreate, chats: Chats) -> ChatDetail:
    return await chats.create(body)


@router.get("/{chat_id}")
async def get_chat(chat_id: uuid.UUID, chats: Chats) -> ChatDetail:
    return await chats.open(chat_id)


@router.patch("/{chat_id}", response_model=ChatOut)
async def rename_chat(chat_id: uuid.UUID, body: ChatRename, chats: Chats) -> Chat:
    return await chats.rename(chat_id, body.title)


@router.delete("/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat(chat_id: uuid.UUID, chats: Chats) -> None:
    await chats.delete(chat_id)
