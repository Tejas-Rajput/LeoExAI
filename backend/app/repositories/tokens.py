import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Chat, TokenReservation
from app.repositories.base import soft_delete


class TokenRepository:
    """Lock the chat row first, so two open panels can't both spend the last tokens."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def left(self, chat: Chat, limit: int) -> int:
        held = await self.db.scalar(
            select(func.coalesce(func.sum(TokenReservation.amount), 0)).where(
                TokenReservation.chat_id == chat.id, TokenReservation.expires_at > func.now()
            )
        )
        return limit - chat.tokens_used - int(held or 0)

    async def reserve(
        self, chat: Chat, limit: int, amount: int, lifetime_s: float
    ) -> TokenReservation | None:
        if amount > await self.left(chat, limit):
            return None
        reservation = TokenReservation(
            id=uuid.uuid4(),
            chat_id=chat.id,
            amount=amount,
            expires_at=datetime.now(UTC) + timedelta(seconds=lifetime_s),
        )
        self.db.add(reservation)
        return reservation

    async def release(self, reservation_id: uuid.UUID) -> None:
        await soft_delete(self.db, TokenReservation, TokenReservation.id == reservation_id)
