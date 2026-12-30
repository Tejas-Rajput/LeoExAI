import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, user_fk


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        Index(
            "uq_users_google_sub", "google_sub", unique=True, postgresql_where="deleted_at IS NULL"
        ),
        CheckConstraint("chat_token_limit > 0", name="chat_token_limit_positive"),
        CheckConstraint("max_answer_tokens > 0", name="max_answer_tokens_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    google_sub: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(320), index=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    chat_token_limit: Mapped[int] = mapped_column(BigInteger)
    max_answer_tokens: Mapped[int] = mapped_column(Integer)


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = user_fk()
    refresh_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime]


class AuthCode(Base):
    __tablename__ = "auth_codes"

    code_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = user_fk()
    code_challenge: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime]
