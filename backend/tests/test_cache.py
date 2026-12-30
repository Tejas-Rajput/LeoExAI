import uuid

import pytest
from sqlalchemy import inspect, update

from app.core.cache import Cache
from app.db.session import SessionLocal, engine
from app.main import app
from app.models import Base, User
from tests.conftest import PAGE, ask, bearer, new_chat, sign_in
from tests.fakes import fakes


async def summarize(http, **more) -> dict:
    return (await ask(http, await new_chat(http), "", action="summarize", **more))[-1]


async def test_same_request_on_an_unchanged_page_is_reused_for_free(owner):
    first = await summarize(owner)
    chat_id = await new_chat(owner)
    events = await ask(owner, chat_id, "", action="summarize")
    assert [e["type"] for e in events] == ["start", "citation", "delta", "done"]
    again = events[-1]
    assert len(fakes.calls) == 1 and again["tokens_used"] == 0
    for field in ("content", "citations", "model", "status"):
        assert again["message"][field] == first["message"][field]
    assert "no tokens" in again["message"]["notice"]
    assert len((await owner.get(f"/chats/{chat_id}")).json()["messages"]) == 2

    await ask(owner, chat_id, "And its height?")
    assert "main point" in fakes.calls[-1]["body"]["contents"][1]["parts"][0]["text"]


async def test_retry_a_changed_page_and_later_questions_are_answered_anew(owner):
    await summarize(owner)
    chat_id = await new_chat(owner)
    await ask(owner, chat_id, "", action="summarize")
    await ask(owner, chat_id, "", action="retry")
    assert len(fakes.calls) == 2
    await summarize(owner, page=PAGE | {"text": PAGE["text"] + " New."})
    assert len(fakes.calls) == 3
    await ask(owner, chat_id, "Same?")
    await ask(owner, chat_id, "Same?")
    assert len(fakes.calls) == 5


async def test_answers_are_not_shared_between_users(owner):
    await summarize(owner)
    owner.headers.update(bearer(await sign_in(owner, "other@example.com")))
    # The same answer length, so that only the user differs.
    async with SessionLocal() as db:
        await db.execute(update(User).values(max_answer_tokens=4000))
        await db.commit()
    await summarize(owner)
    assert len(fakes.calls) == 2


async def test_failed_answers_are_not_kept_and_deleting_a_chat_clears_them(owner):
    fakes.break_after = 3
    await summarize(owner)
    fakes.break_after = None
    chat_id = await new_chat(owner)
    await ask(owner, chat_id, "", action="summarize")
    assert len(fakes.calls) == 2
    await owner.delete(f"/chats/{chat_id}")
    await summarize(owner)
    assert len(fakes.calls) == 3


async def test_page_text_is_not_in_redis(owner):
    await summarize(owner, page=PAGE | {"text": PAGE["text"] + "\nSECRET-PAGE-TEXT-42"})
    redis = app.state.cache._redis
    values = [await redis.get(key) async for key in redis.scan_iter("answer:*")]
    assert len(values) == 1 and "SECRET-PAGE-TEXT-42" not in values[0]


async def test_everything_works_without_redis(owner, monkeypatch):
    down = app.state.cache
    monkeypatch.setattr(down, "_redis", Cache("redis://localhost:1/0", 3600)._redis)
    fakes.failures = {"gem-a": [(401, {"error": {"code": 401, "message": "no"}})]}
    assert (await summarize(owner))["message"]["status"] == "complete"
    assert (await summarize(owner))["message"]["status"] == "complete"
    assert [c["key"] for c in fakes.calls] == ["gem-a", "gem-b", "gem-b"]
    user = uuid.uuid4()
    monkeypatch.setattr("app.core.cache.time.time", lambda: 1_000_000.0)
    assert [await down.allow_question(user, 2) for _ in range(3)] == [True, True, False]


@pytest.mark.parametrize("table", Base.metadata.sorted_tables, ids=lambda t: t.name)
async def test_schema_file_matches_the_models(running, table):
    def read(connection):
        found = inspect(connection)
        return (
            {c["name"]: (str(c["type"]), c["nullable"]) for c in found.get_columns(table.name)},
            {
                i["name"]
                for i in found.get_indexes(table.name)
                if not i.get("duplicates_constraint")
            },
        )

    async with engine.connect() as connection:
        columns, indexes = await connection.run_sync(read)
        dialect = connection.dialect
    expected = {
        c.name: (c.type.compile(dialect).replace(" WITH TIME ZONE", ""), c.nullable)
        for c in table.columns
    }
    assert {k: (t.replace(" WITH TIME ZONE", ""), n) for k, (t, n) in columns.items()} == expected
    assert indexes == {i.name for i in table.indexes}
