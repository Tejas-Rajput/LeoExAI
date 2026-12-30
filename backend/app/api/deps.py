from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotSignedIn
from app.db.session import get_db
from app.models import Session, User
from app.services.auth import AuthService
from app.services.chats import ChatService

bearer = HTTPBearer(auto_error=False)
Db = Annotated[AsyncSession, Depends(get_db)]


async def auth_service(db: Db) -> AuthService:
    return AuthService(db)


Auth = Annotated[AuthService, Depends(auth_service)]


async def current_session(
    auth: Auth, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> tuple[User, Session]:
    if credentials is None:
        raise NotSignedIn
    return await auth.authenticate(credentials.credentials)


CurrentSession = Annotated[tuple[User, Session], Depends(current_session)]


async def current_user(current: CurrentSession) -> User:
    return current[0]


CurrentUser = Annotated[User, Depends(current_user)]


async def chat_service(db: Db, user: CurrentUser, request: Request) -> ChatService:
    state = request.app.state
    return ChatService(db, state.answers, state.cache, user)


Chats = Annotated[ChatService, Depends(chat_service)]
