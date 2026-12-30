import argparse
import asyncio

from app.db.session import SessionLocal, engine
from app.repositories.users import UserRepository


async def show_users() -> None:
    async with SessionLocal() as db:
        for user in await UserRepository(db).all():
            print(f"{user.email}  chat={user.chat_token_limit}  answer={user.max_answer_tokens}")


async def set_limit(email: str, chat: int | None, answer: int | None) -> None:
    async with SessionLocal() as db:
        users = await UserRepository(db).by_email(email)
        if not users:
            raise SystemExit(f"No user with the email {email}. They need to sign in once first.")
        for user in users:
            user.chat_token_limit = chat or user.chat_token_limit
            user.max_answer_tokens = answer or user.max_answer_tokens
        await db.commit()
    await show_users()


async def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("users", help="list users and their limits")
    limit = commands.add_parser("set-limit", help="change a user's token limits")
    limit.add_argument("email")
    limit.add_argument("--chat", type=int, help="tokens per chat, input and output")
    limit.add_argument("--answer", type=int, help="longest single answer, in tokens")
    args = parser.parse_args()
    if args.command == "users":
        await show_users()
    else:
        await set_limit(args.email, args.chat, args.answer)
    await engine.dispose()


asyncio.run(main())
