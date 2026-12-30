import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Chat, Message, TokenReservation
from app.repositories.base import soft_delete


class ChatRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def owned_by(self, user_id: uuid.UUID, chat_id: uuid.UUID) -> Chat | None:
        return await self.db.scalar(select(Chat).where(Chat.id == chat_id, Chat.user_id == user_id))

    async def ids_of(self, user_id: uuid.UUID) -> list[uuid.UUID]:
        return list(await self.db.scalars(select(Chat.id).where(Chat.user_id == user_id)))

    async def search(self, user_id: uuid.UUID, term: str, limit: int) -> list[Chat]:
        query = select(Chat).where(Chat.user_id == user_id)
        if term:
            query = query.where(
                Chat.title.icontains(term, autoescape=True)
                | Chat.page_title.icontains(term, autoescape=True)
                | Chat.page_url.icontains(term, autoescape=True)
            )
        return list(await self.db.scalars(query.order_by(Chat.updated_at.desc()).limit(limit)))

    async def lock(self, chat_id: uuid.UUID) -> Chat | None:
        return await self.db.get(Chat, chat_id, with_for_update=True, populate_existing=True)

    async def delete(self, chat_id: uuid.UUID) -> None:
        await soft_delete(self.db, TokenReservation, TokenReservation.chat_id == chat_id)
        await soft_delete(self.db, Message, Message.chat_id == chat_id)
        await soft_delete(self.db, Chat, Chat.id == chat_id)


class MessageRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def of_chat(self, chat_id: uuid.UUID, after_id: int = 0) -> list[Message]:
        return list(
            await self.db.scalars(
                select(Message)
                .where(Message.chat_id == chat_id, Message.id > after_id)
                .order_by(Message.id)
            )
        )

    async def last_question(self, chat_id: uuid.UUID) -> Message | None:
        return await self.db.scalar(
            select(Message)
            .where(Message.chat_id == chat_id, Message.role == "user")
            .order_by(Message.id.desc())
            .limit(1)
        )

    async def delete_after(self, chat_id: uuid.UUID, message_id: int) -> None:
        await soft_delete(self.db, Message, Message.chat_id == chat_id, Message.id > message_id)
