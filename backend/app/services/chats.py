import uuid
from collections.abc import AsyncIterator
from urllib.parse import urldefrag

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.workflow import Page
from app.core.cache import Cache
from app.core.config import get_settings
from app.core.exceptions import ChatNotFound, DifferentPage, TooManyQuestions
from app.models import Chat, User
from app.repositories.chats import ChatRepository, MessageRepository
from app.repositories.users import UserRepository
from app.schemas.chat import ChatCreate, ChatDetail, ChatOut
from app.schemas.message import AskRequest, MessageOut
from app.services.answers import AnswerService, Event

MAX_LISTED = 200


class ChatService:
    def __init__(self, db: AsyncSession, answers: AnswerService, cache: Cache, user: User) -> None:
        self.db = db
        self.answers = answers
        self.cache = cache
        self.user = user
        self.chats = ChatRepository(db)
        self.messages = MessageRepository(db)

    async def _owned(self, chat_id: uuid.UUID) -> Chat:
        """The same error for a missing chat and for someone else's, so ids can't be probed."""
        chat = await self.chats.owned_by(self.user.id, chat_id)
        if chat is None:
            raise ChatNotFound
        return chat

    def _detail(self, chat: Chat, messages: list) -> ChatDetail:
        return ChatDetail(
            **ChatOut.model_validate(chat).model_dump(),
            token_limit=self.user.chat_token_limit,
            messages=[MessageOut.model_validate(message) for message in messages],
        )

    async def search(self, term: str) -> list[Chat]:
        return await self.chats.search(self.user.id, term.strip(), MAX_LISTED)

    async def create(self, body: ChatCreate) -> ChatDetail:
        title = body.page_title.strip() or body.page_url.host or "Untitled page"
        chat = Chat(
            user_id=self.user.id,
            title=title[:200],
            page_url=str(body.page_url),
            page_title=title,
        )
        self.db.add(chat)
        await self.db.commit()
        return self._detail(chat, [])

    async def open(self, chat_id: uuid.UUID) -> ChatDetail:
        chat = await self._owned(chat_id)
        return self._detail(chat, await self.messages.of_chat(chat.id))

    async def rename(self, chat_id: uuid.UUID, title: str) -> Chat:
        chat = await self._owned(chat_id)
        chat.title = title
        await self.db.commit()
        return chat

    async def delete(self, chat_id: uuid.UUID) -> None:
        chat = await self._owned(chat_id)
        await self.answers.stop_and_wait(chat_id)
        await self.chats.delete(chat.id)
        await self.db.commit()
        await self.cache.forget_answers(self.user.id)

    async def ask(self, chat_id: uuid.UUID, body: AskRequest) -> AsyncIterator[Event]:
        chat = await self._owned(chat_id)
        if urldefrag(body.page.url).url != urldefrag(chat.page_url).url:
            raise DifferentPage
        if not await self.cache.allow_question(self.user.id, get_settings().requests_per_minute):
            raise TooManyQuestions
        page = Page(body.page.url, body.page.title, body.page.text)
        await self.db.close()  # an answer can take minutes, so don't hold a connection for it
        return await self.answers.start(self.user, chat_id, body.action, body.text, page)

    async def stop(self, chat_id: uuid.UUID) -> None:
        await self._owned(chat_id)
        self.answers.stop(chat_id)

    async def delete_account(self) -> None:
        for chat_id in await self.chats.ids_of(self.user.id):
            await self.answers.stop_and_wait(chat_id)
        await UserRepository(self.db).delete(self.user.id)
        await self.db.commit()
        await self.cache.forget_answers(self.user.id)
