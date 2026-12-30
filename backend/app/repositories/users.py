import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuthCode, Chat, Message, Session, TokenReservation, UsageEvent, User
from app.repositories.base import soft_delete


class UserRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def by_google_sub(self, google_sub: str) -> User | None:
        return await self.db.scalar(select(User).where(User.google_sub == google_sub))

    async def by_email(self, email: str) -> list[User]:
        return list(await self.db.scalars(select(User).where(User.email == email.lower())))

    async def all(self) -> list[User]:
        return list(await self.db.scalars(select(User).order_by(User.created_at)))

    async def with_open_session(
        self, user_id: uuid.UUID, session_id: uuid.UUID
    ) -> tuple[User, Session] | None:
        row = (
            await self.db.execute(
                select(User, Session)
                .join(Session, Session.user_id == User.id)
                .where(
                    User.id == user_id,
                    Session.id == session_id,
                    Session.expires_at > func.now(),
                )
            )
        ).one_or_none()
        return (row[0], row[1]) if row else None

    async def lock_session(self, session_id: uuid.UUID) -> Session | None:
        return await self.db.get(Session, session_id, with_for_update=True)

    async def take_code(self, code_hash: str) -> AuthCode | None:
        """One statement, so a code works once even for two requests at the same time."""
        code = await self.db.scalar(
            update(AuthCode)
            .where(AuthCode.code_hash == code_hash, AuthCode.deleted_at.is_(None))
            .values(deleted_at=func.now())
            .returning(AuthCode)
        )
        return code if code is not None and code.expires_at > datetime.now(UTC) else None

    async def end_session(self, session_id: uuid.UUID) -> None:
        await soft_delete(self.db, Session, Session.id == session_id)

    async def delete(self, user_id: uuid.UUID) -> None:
        chats = select(Chat.id).where(Chat.user_id == user_id).scalar_subquery()
        await soft_delete(self.db, TokenReservation, TokenReservation.chat_id.in_(chats))
        await soft_delete(self.db, Message, Message.chat_id.in_(chats))
        for model in (Chat, UsageEvent, AuthCode, Session):
            await soft_delete(self.db, model, model.user_id == user_id)
        await soft_delete(self.db, User, User.id == user_id)
