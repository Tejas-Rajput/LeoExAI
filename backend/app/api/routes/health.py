from fastapi import APIRouter
from sqlalchemy import text

from app.api.deps import Db

router = APIRouter()


@router.get("/health", include_in_schema=False)
async def health(db: Db) -> dict[str, str]:
    await db.execute(text("SELECT 1"))
    return {"status": "ok"}
