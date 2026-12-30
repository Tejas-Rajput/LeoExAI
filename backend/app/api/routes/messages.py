import uuid

from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse

from app.api.deps import Chats
from app.api.sse import as_sse
from app.schemas.message import AskRequest

router = APIRouter(prefix="/chats/{chat_id}", tags=["messages"])


@router.post("/messages", response_class=StreamingResponse)
async def ask(chat_id: uuid.UUID, body: AskRequest, chats: Chats) -> StreamingResponse:
    return StreamingResponse(
        as_sse(await chats.ask(chat_id, body)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.post("/stop", status_code=status.HTTP_204_NO_CONTENT)
async def stop_answer(chat_id: uuid.UUID, chats: Chats) -> None:
    await chats.stop(chat_id)
