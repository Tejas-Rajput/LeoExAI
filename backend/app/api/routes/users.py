from fastapi import APIRouter, status

from app.api.deps import Chats, CurrentUser
from app.models import User
from app.schemas.user import UserOut

router = APIRouter(prefix="/me", tags=["users"])


@router.get("", response_model=UserOut)
async def me(user: CurrentUser) -> User:
    return user


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(chats: Chats) -> None:
    await chats.delete_account()
