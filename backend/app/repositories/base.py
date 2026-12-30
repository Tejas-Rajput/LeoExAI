from sqlalchemy import ColumnElement, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Base


async def soft_delete(db: AsyncSession, model: type[Base], *where: ColumnElement[bool]) -> None:
    await db.execute(
        update(model)
        .where(*where, model.deleted_at.is_(None))
        .values(deleted_at=func.now())
        .execution_options(synchronize_session=False)
    )
