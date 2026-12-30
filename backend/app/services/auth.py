import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import NotSignedIn, SignInExpired
from app.core.security import (
    make_access_token,
    new_secret,
    pkce_matches,
    read_access_token,
    same_hash,
    sha256,
)
from app.models import AuthCode, Session, User
from app.repositories.users import UserRepository
from app.schemas.auth import TokenPair

log = logging.getLogger("leoex.auth")
CODE_LIFETIME = timedelta(minutes=1)


class AuthService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.users = UserRepository(db)

    async def authenticate(self, access_token: str) -> tuple[User, Session]:
        """The session is checked in the database, so signing out takes effect at once."""
        found = await self.users.with_open_session(*read_access_token(access_token))
        if found is None:
            raise NotSignedIn
        return found

    async def finish_google_sign_in(self, claims: dict, code_challenge: str) -> str:
        user = await self._save_user(claims)
        code = new_secret()
        self.db.add(
            AuthCode(
                code_hash=sha256(code),
                user_id=user.id,
                code_challenge=code_challenge,
                expires_at=datetime.now(UTC) + CODE_LIFETIME,
            )
        )
        await self.db.commit()
        log.info("signed in user=%s", user.id)
        return code

    async def _save_user(self, claims: dict) -> User:
        settings = get_settings()
        email = claims["email"].lower()
        user = await self.users.by_google_sub(claims["sub"])
        if user is None:
            owner = email in settings.owners
            user = User(
                google_sub=claims["sub"],
                chat_token_limit=(
                    settings.owner_chat_token_limit if owner else settings.default_chat_token_limit
                ),
                max_answer_tokens=(
                    settings.owner_max_answer_tokens
                    if owner
                    else settings.default_max_answer_tokens
                ),
            )
            self.db.add(user)
        user.email = email
        user.name = (claims.get("name") or "")[:200]
        await self.db.flush()
        return user

    async def exchange_code(self, code: str, code_verifier: str) -> TokenPair:
        found = await self.users.take_code(sha256(code))
        if found is None or not pkce_matches(code_verifier, found.code_challenge):
            await self.db.commit()  # a wrong attempt still uses up the code
            raise SignInExpired
        session = Session(id=uuid.uuid4(), user_id=found.user_id)
        self.db.add(session)
        return await self._new_tokens(session)

    async def refresh(self, refresh_token: str) -> TokenPair:
        """A used token means it was copied, so the whole session ends."""
        session_id, _, secret = refresh_token.partition(".")
        try:
            session = await self.users.lock_session(uuid.UUID(session_id))
        except ValueError as exc:
            raise NotSignedIn from exc
        now = datetime.now(UTC)
        if session is None or session.expires_at <= now:
            raise NotSignedIn
        if not same_hash(secret, session.refresh_hash):
            await self.sign_out(session)
            raise NotSignedIn
        return await self._new_tokens(session)

    async def _new_tokens(self, session: Session) -> TokenPair:
        secret = new_secret()
        session.refresh_hash = sha256(secret)
        session.expires_at = datetime.now(UTC) + timedelta(days=get_settings().refresh_token_days)
        await self.db.commit()
        access_token, expires_in = make_access_token(session.user_id, session.id)
        return TokenPair(
            access_token=access_token,
            refresh_token=f"{session.id}.{secret}",
            expires_in=expires_in,
        )

    async def sign_out(self, session: Session) -> None:
        await self.users.end_session(session.id)
        await self.db.commit()
