import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from app.ai.key_router import AnswerInterrupted, KeyRouter, NoKeyAvailable
from app.ai.prompts import SUMMARY_REQUEST
from app.ai.workflow import GRAPH, Page, TurnContext
from app.core.cache import Cache
from app.core.config import get_settings
from app.core.exceptions import ChatBusy, NothingToRetry
from app.db.session import SessionLocal
from app.models import Chat, Message, UsageEvent, User
from app.repositories.chats import ChatRepository, MessageRepository
from app.repositories.tokens import TokenRepository
from app.schemas.message import Action, MessageOut

log = logging.getLogger("leoex.turns")

SUMMARY_LABEL = "Summarize this page"
Event = dict[str, Any]


def explain(exc: BaseException) -> str:
    match exc:
        case NoKeyAvailable(configured=False):
            return "No AI key is set up yet. Add a Gemini or Mistral key to the server's .env file."
        case NoKeyAvailable(retry_after=float(wait)) if wait <= 120:
            return f"The AI services are busy. Try again in about {max(5, round(wait))} seconds."
        case NoKeyAvailable():
            return "No AI service could answer right now. Try again later."
        case AnswerInterrupted():
            return "The answer was cut off. Press Retry to get a new one."
        case TimeoutError():
            return "The answer took too long and was stopped. Press Retry to try again."
    return "Something went wrong while answering. Press Retry to try again."


class AnswerService:
    """Answers in progress live in memory, so run one server process."""

    def __init__(self, keys: KeyRouter, cache: Cache) -> None:
        self.keys = keys
        self.cache = cache
        self._active: dict[uuid.UUID, asyncio.Task[None]] = {}
        self._saving: set[asyncio.Task[Event]] = set()

    def stop(self, chat_id: uuid.UUID) -> bool:
        task = self._active.get(chat_id)
        return task is not None and task.cancel()

    async def stop_and_wait(self, chat_id: uuid.UUID) -> None:
        if self.stop(chat_id):
            await asyncio.wait([self._active[chat_id]], timeout=10)

    async def shutdown(self) -> None:
        tasks = list(self._active.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks, timeout=10)
        if self._saving:
            await asyncio.wait(self._saving, timeout=10)

    async def start(
        self,
        user: User,
        chat_id: uuid.UUID,
        action: Action,
        text: str,
        page: Page,
    ) -> AsyncIterator[Event]:
        if chat_id in self._active:
            raise ChatBusy
        queue: asyncio.Queue[Event | None] = asyncio.Queue()
        ready: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        task = asyncio.create_task(self._run(user, chat_id, action, text, page, queue, ready))
        self._active[chat_id] = task

        def finished(done: asyncio.Task[None]) -> None:
            self._active.pop(chat_id, None)
            queue.put_nowait(None)
            if not ready.done():
                ready.cancel()
            if not done.cancelled() and done.exception():
                log.error("turn could not be saved", exc_info=done.exception())

        task.add_done_callback(finished)
        await ready
        return self._events(task, queue)

    @staticmethod
    async def _events(
        task: asyncio.Task[None], queue: asyncio.Queue[Event | None]
    ) -> AsyncIterator[Event]:
        try:
            while (event := await queue.get()) is not None:
                yield event
        finally:
            task.cancel()

    async def _run(self, user, chat_id, action, text, page, queue, ready) -> None:
        started = time.monotonic()
        settings = get_settings()
        question: Message | None = None
        if action == "retry":
            async with SessionLocal() as db:
                question = await MessageRepository(db).last_question(chat_id)
            if question is None:
                ready.set_exception(NothingToRetry())
                return
        ready.set_result(None)

        kind = question.kind if question else ("summary" if action == "summarize" else "question")
        request = SUMMARY_REQUEST if kind == "summary" else (question.content if question else text)
        saved: list[Message] = []

        async def save_question(db, chat: Chat) -> None:
            if question is not None:
                await MessageRepository(db).delete_after(chat_id, question.id)
                saved.append(question)
            else:
                shown = SUMMARY_LABEL if kind == "summary" else text
                message = Message(chat_id=chat_id, role="user", kind=kind, content=shown)
                message.status, message.citations = "complete", []
                db.add(message)
                await db.flush()
                saved.append(message)
            chat.updated_at = datetime.now(UTC)

        ctx = TurnContext(
            user=user,
            chat_id=chat_id,
            kind=kind,
            request=request,
            page=page,
            router=self.keys,
            cache=self.cache,
            may_reuse=action != "retry",
            prompt_token_cap=settings.prompt_token_cap,
            reservation_s=settings.answer_timeout_s * 2,
            on_reserved=save_question,
        )
        status, problem, limit_reached = "complete", None, False
        try:
            async with asyncio.timeout(settings.answer_timeout_s):
                async for mode, data in GRAPH.astream(
                    {}, context=ctx, stream_mode=["custom", "values"]
                ):
                    if mode == "values":
                        limit_reached = data.get("outcome") == "limit_reached"
                    elif data["type"] == "reserved":
                        out = MessageOut.model_validate(saved[0]).model_dump(mode="json")
                        queue.put_nowait({"type": "start", "message": out})
                    else:
                        queue.put_nowait(data)
        except asyncio.CancelledError:
            status = "stopped"
            asyncio.current_task().uncancel()
        except Exception as exc:
            status, problem = "failed", explain(exc)
            if not isinstance(exc, (NoKeyAvailable, AnswerInterrupted, TimeoutError)):
                # The type only: a provider's message could contain page text.
                log.error("turn failed chat=%s error=%s", chat_id, type(exc).__name__)

        if limit_reached:
            queue.put_nowait(
                {
                    "type": "error",
                    "code": "limit_reached",
                    "message": "This chat has too few tokens left. Start a new chat to go on.",
                }
            )
        elif ctx.reservation_id is None and not saved:
            message = problem or "The answer was stopped."
            queue.put_nowait({"type": "error", "code": status, "message": message})
        else:
            # Shielded, so closing the panel at this moment can't lose the answer or its tokens.
            saving = asyncio.create_task(self._settle(ctx, status, problem))
            self._saving.add(saving)
            saving.add_done_callback(self._saving.discard)
            queue.put_nowait(await asyncio.shield(saving))
        log.info(
            "turn chat=%s kind=%s status=%s limit_reached=%s calls=%d providers=%s tokens=%d "
            "quotes_kept=%d quotes_dropped=%d charts_kept=%d charts_dropped=%d seconds=%.1f",
            chat_id, kind, status, limit_reached, len(ctx.calls),
            ",".join(c.provider for c in ctx.calls if c.started) or "none",
            sum(c.input_tokens + c.output_tokens for c in ctx.calls),
            len(ctx.citations.citations), ctx.citations.dropped,
            ctx.charts.kept, ctx.charts.dropped, time.monotonic() - started,
        )  # fmt: skip

    async def _settle(self, ctx: TurnContext, status: str, problem: str | None) -> Event:
        used = 0
        model = ctx.reused["model"] if ctx.reused else None
        final = next((c for c in reversed(ctx.calls) if c.purpose == "answer"), None)
        content = "".join(ctx.answer).strip()
        notice = problem or ctx.notice
        if final and final.started:
            model = final.model
        if status == "complete" and final:
            if final.finish == "length":
                notice = "The answer reached its length limit. Ask LeoExAI to continue."
            elif final.finish == "blocked" or not content:
                status = "failed"
                notice = "The AI service declined to answer this. Try asking in another way."
        async with SessionLocal() as db:
            chat = await ChatRepository(db).lock(ctx.chat_id)
            for call in ctx.calls:
                if not call.started:
                    continue
                call.close()
                used += call.input_tokens + call.output_tokens
                db.add(
                    UsageEvent(
                        user_id=ctx.user.id,
                        chat_id=ctx.chat_id,
                        purpose=call.purpose,
                        provider=call.provider,
                        model=call.model,
                        input_tokens=call.input_tokens,
                        output_tokens=call.output_tokens,
                        estimated=call.estimated,
                    )
                )
            if chat is None:
                await db.commit()
                return {"type": "error", "code": "deleted", "message": "This chat was deleted."}
            if ctx.reservation_id:
                await TokenRepository(db).release(ctx.reservation_id)
            chat.tokens_used += used
            chat.updated_at = datetime.now(UTC)
            if ctx.summary_upto > chat.summary_upto:
                chat.history_summary, chat.summary_upto = ctx.summary, ctx.summary_upto
            message = Message(
                chat_id=chat.id,
                role="assistant",
                kind=ctx.kind,
                status=status,
                content=content,
                citations=ctx.citations.citations,
                notice=notice,
                model=model,
            )
            db.add(message)
            await db.commit()
            if status == "complete" and ctx.cache_key and final and notice is None:
                answer = {"content": content, "citations": message.citations, "model": model}
                await self.cache.save_answer(ctx.user.id, ctx.cache_key, answer)
            return {
                "type": "done",
                "message": MessageOut.model_validate(message).model_dump(mode="json"),
                "tokens_used": chat.tokens_used,
                "token_limit": ctx.user.chat_token_limit,
            }
