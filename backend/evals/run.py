import argparse
import asyncio
import json
import time
from datetime import datetime
from pathlib import Path

import asyncpg

from app.core.config import get_settings
from evals.scoring import problems
from evals.sheet import score_sheet

HERE = Path(__file__).parent
DATABASE = "leoex_quality_check"
BUSY_WAIT_S = 65
ATTEMPTS = 3


def load_cases(only: list[str]) -> list[dict]:
    cases = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    ids = [case["id"] for case in cases]
    if len(set(ids)) != len(ids):
        raise SystemExit("Two questions have the same id.")
    if unknown := set(only) - set(ids):
        raise SystemExit(f"No question has the id {', '.join(sorted(unknown))}.")
    earlier = {case["after"] for case in cases if case["id"] in only and "after" in case}
    return [case for case in cases if not only or case["id"] in {*only, *earlier}]


async def make_database(address: str) -> str:
    """A database of its own, so the check leaves nothing in the real one."""
    plain = address.replace("+asyncpg", "")
    admin = await asyncpg.connect(plain)
    try:
        await admin.execute(f"DROP DATABASE IF EXISTS {DATABASE} WITH (FORCE)")
        await admin.execute(f"CREATE DATABASE {DATABASE}")
    finally:
        await admin.close()
    fresh = await asyncpg.connect(plain, database=DATABASE)
    try:
        await fresh.execute((HERE.parent / "schema.sql").read_text(encoding="utf-8"))
    finally:
        await fresh.close()
    return address.rsplit("/", 1)[0] + f"/{DATABASE}"


async def drop_database(address: str) -> None:
    admin = await asyncpg.connect(address.replace("+asyncpg", ""))
    try:
        await admin.execute(f"DROP DATABASE IF EXISTS {DATABASE} WITH (FORCE)")
    finally:
        await admin.close()


async def ask(answers, user, chat_id, case: dict, page, retry: bool) -> dict:
    started = time.monotonic()
    first = None
    action = "retry" if retry else ("ask" if case["question"] else "summarize")
    last: dict = {}
    async for event in await answers.start(user, chat_id, action, case["question"] or "", page):
        if event["type"] == "delta" and first is None:
            first = time.monotonic() - started
        last = event
    if last.get("type") != "done":
        problem = {"status": "failed", "content": "", "citations": [], "model": None}
        return problem | {"notice": last.get("message", "No answer"), "tokens_used": 0}
    seconds = {
        "first_words_s": first and round(first, 1),
        "seconds": round(time.monotonic() - started, 1),
    }
    return last["message"] | seconds | {"tokens_used": last["tokens_used"]}


async def run(cases: list[dict], pause: float) -> list[dict]:
    from app.ai.key_router import KeyRouter
    from app.ai.workflow import Page
    from app.core.cache import Cache
    from app.db.session import SessionLocal, engine
    from app.models import Chat, User
    from app.services.answers import AnswerService

    settings = get_settings()
    cache = Cache(settings.redis_url, 60)
    keys = KeyRouter.from_settings(settings, cache)
    if not keys.keys:
        raise SystemExit("There is no AI key in .env.")
    answers = AnswerService(keys, cache)
    async with SessionLocal() as db:
        user = User(
            google_sub="quality-check",
            email="quality-check@example.com",
            chat_token_limit=settings.owner_chat_token_limit,
            max_answer_tokens=settings.owner_max_answer_tokens,
        )
        db.add(user)
        await db.commit()

    results: list[dict] = []
    chats: dict[str, object] = {}
    spent: dict[object, int] = {}
    try:
        for number, case in enumerate(cases, 1):
            page = Page(**json.loads((HERE / f"pages/{case['page']}.json").read_text("utf-8")))
            chat_id = chats.get(case.get("after", ""))
            if chat_id is None:
                async with SessionLocal() as db:
                    chat = Chat(user_id=user.id, title=page.title[:200], page_url=page.url,
                                page_title=page.title)  # fmt: skip
                    db.add(chat)
                    await db.commit()
                    chat_id = chat.id
            chats[case["id"]] = chat_id
            print(f"{number:>2}/{len(cases)} {case['id']:<18}", end="", flush=True)
            for attempt in range(1, ATTEMPTS + 1):
                message = await ask(answers, user, chat_id, case, page, retry=attempt > 1)
                if message["status"] == "complete" or attempt == ATTEMPTS:
                    break
                print(f" waiting ({message['notice']})", end="", flush=True)
                await asyncio.sleep(BUSY_WAIT_S)
            total = message.pop("tokens_used")
            found = problems(case, message)
            results.append(
                case
                | {"page_url": page.url, "answer": message["content"]}
                | {key: message[key] for key in ("status", "notice", "model", "citations")}
                | {key: message.get(key) for key in ("first_words_s", "seconds")}
                | {"tokens": max(0, total - spent.get(chat_id, 0)), "problems": found}
            )
            spent[chat_id] = max(total, spent.get(chat_id, 0))
            print(f" {'ok' if not found else 'check: ' + '; '.join(found)}")
            if [r["status"] for r in results[-3:]] == ["failed"] * 3:
                print("Stopped, because three questions in a row got no answer.")
                break
            if number < len(cases):
                await asyncio.sleep(pause)
    finally:
        await answers.shutdown()
        await cache.close()
        await engine.dispose()
    return results


async def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m evals.run")
    parser.add_argument("ids", nargs="*", help="run only these questions")
    parser.add_argument("--pause", type=float, default=6, help="seconds between questions")
    args = parser.parse_args()
    cases = load_cases(args.ids)
    settings = get_settings()
    address = settings.database_url
    started = datetime.now().astimezone()
    folder = HERE / "results" / started.strftime("%Y-%m-%d-%H%M%S")
    folder.mkdir(parents=True)
    settings.database_url = await make_database(address)
    try:
        results = await run(cases, args.pause)
    finally:
        await drop_database(address)

    lines = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in results)
    (folder / "results.jsonl").write_text(lines, encoding="utf-8")
    (folder / "score-sheet.html").write_text(
        score_sheet(folder.name, results, len(cases)), encoding="utf-8"
    )
    passed = sum(not row["problems"] for row in results)
    print(f"\nAutomatic check: {passed} of {len(cases)} passed.")
    print(f"Tokens used: {sum(row['tokens'] for row in results):,}")
    print(f"Now open backend/evals/results/{folder.name}/score-sheet.html")


if __name__ == "__main__":
    asyncio.run(main())
