from sqlalchemy import text

from app.db.session import SessionLocal
from app.models import Base
from tests.conftest import ask, bearer, new_chat, sign_in
from tests.fakes import fakes

TABLES = sorted(Base.metadata.tables)


async def sql(query: str) -> list:
    async with SessionLocal() as db:
        result = await db.execute(text(query))
        await db.commit()
        return list(result) if result.returns_rows else []


async def test_a_new_row_starts_with_equal_dates_and_any_change_moves_updated_at(owner):
    await ask(owner, await new_chat(owner))
    [before] = await sql("SELECT created_at, updated_at, deleted_at FROM users")
    assert before.created_at == before.updated_at and before.deleted_at is None
    for table in TABLES:
        await sql(f"UPDATE {table} SET deleted_at = deleted_at")
        rows = await sql(f"SELECT created_at, updated_at FROM {table}")
        assert rows, table
        assert all(row.updated_at > row.created_at for row in rows), table


async def test_rename_returns_the_new_updated_at(owner):
    chat_id = await new_chat(owner)
    before = (await owner.get(f"/chats/{chat_id}")).json()
    renamed = (await owner.patch(f"/chats/{chat_id}", json={"title": "New"})).json()
    assert renamed["updated_at"] > before["updated_at"]
    assert (await owner.get(f"/chats/{chat_id}")).json()["updated_at"] == renamed["updated_at"]


async def test_a_deleted_chat_is_hidden_but_kept(owner):
    kept, chat_id = await new_chat(owner), await new_chat(owner)
    await ask(owner, chat_id)
    assert (await owner.delete(f"/chats/{chat_id}")).status_code == 204

    assert [chat["id"] for chat in (await owner.get("/chats")).json()] == [kept]
    for reply in (
        await owner.get(f"/chats/{chat_id}"),
        await owner.patch(f"/chats/{chat_id}", json={"title": "x"}),
        await owner.delete(f"/chats/{chat_id}"),
        await owner.post(f"/chats/{chat_id}/stop"),
    ):
        assert reply.status_code == 404
    [chat] = await sql(f"SELECT updated_at, deleted_at FROM chats WHERE id = '{chat_id}'")
    assert chat.deleted_at is not None and chat.updated_at == chat.deleted_at
    messages = await sql("SELECT deleted_at FROM messages")
    assert [row.deleted_at for row in messages] == [chat.deleted_at] * 2


async def test_retry_keeps_the_replaced_answer_as_deleted(owner):
    chat_id = await new_chat(owner)
    await ask(owner, chat_id)
    fakes.reply = "Second try."
    await ask(owner, chat_id, "", action="retry")
    rows = await sql("SELECT content, deleted_at FROM messages ORDER BY id")
    assert [row.deleted_at is None for row in rows] == [True, False, True]
    assert rows[2].content == "Second try."


async def test_a_deleted_account_is_kept_and_signing_in_again_starts_fresh(owner):
    await ask(owner, await new_chat(owner))
    old = owner.headers["Authorization"]
    assert (await owner.delete("/me")).status_code == 204
    for table in TABLES:
        rows = await sql(f"SELECT deleted_at FROM {table}")
        assert rows and all(row.deleted_at for row in rows), table

    owner.headers.update(bearer(await sign_in(owner, "owner@example.com")))
    assert (await owner.get("/chats")).json() == []
    assert (await owner.get("/me", headers={"Authorization": old})).status_code == 401
    assert len(await sql("SELECT id FROM users")) == 2
