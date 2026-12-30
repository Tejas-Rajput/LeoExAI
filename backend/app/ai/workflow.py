import logging
import math
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Literal, TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from app.ai import prompts
from app.ai.charts import ChartFilter, chart_blocks, strip_text_drawings
from app.ai.citations import CitationFilter, strip_citations
from app.ai.key_router import Call, KeyRouter
from app.ai.prompts import Prompt, Turn
from app.ai.text import estimate_tokens, select_passages, truncate_to_tokens
from app.core.cache import Cache, fingerprint
from app.db.session import SessionLocal
from app.models import Chat, Message, User
from app.repositories.chats import ChatRepository, MessageRepository
from app.repositories.tokens import TokenRepository

log = logging.getLogger(__name__)

MAX_PARTS = 8
MIN_PROMPT_TOKENS = 3_000
HISTORY_TOKENS = 12_000
RECENT_MESSAGES = 6
CONDENSE_INPUT_TOKENS = 20_000
OVERHEAD_TOKENS = 200

LONG_PAGE = "This page is long, so this answer uses only the parts that fit best."
REUSED = (
    "This is LeoExAI's earlier answer to the same request, so it used no tokens. "
    "Press Retry for a new one."
)
LOW_TOKENS = "This chat is close to its token limit, so this answer uses only part of the page."
CHART_DROPPED = "A chart was left out, because its numbers could not be matched to the page."


@dataclass(frozen=True)
class Page:
    url: str
    title: str
    text: str


@dataclass
class TurnContext:
    user: User
    chat_id: object
    kind: Literal["question", "summary"]
    request: str
    page: Page
    router: KeyRouter
    cache: Cache
    may_reuse: bool
    prompt_token_cap: int
    reservation_s: float
    on_reserved: Callable[..., Awaitable[None]]

    citations: CitationFilter = field(init=False)
    charts: ChartFilter = field(init=False)
    calls: list[Call] = field(default_factory=list)
    answer: list[str] = field(default_factory=list)
    reservation_id: object = None
    cache_key: str | None = None
    reused: dict | None = None
    notice: str | None = None
    summary: str = ""
    summary_upto: int = 0
    history: list[tuple[int, Turn]] = field(default_factory=list)
    to_condense: list[tuple[int, Turn]] = field(default_factory=list)
    page_input: str = ""
    parts: list[str] = field(default_factory=list)
    cost: int = 0
    may_redraw: bool = False

    def __post_init__(self) -> None:
        self.citations = CitationFilter(self.page.text)
        self.charts = ChartFilter(self.page.text)

    def new_call(self, purpose: str) -> Call:
        call = Call(purpose)
        self.calls.append(call)
        return call


class State(TypedDict, total=False):
    outcome: Literal["ok", "limit_reached"]


Ctx = Runtime[TurnContext]


def past_answer(content: str) -> str:
    return strip_text_drawings(strip_citations(content)) or "(no text)"


def answered_pairs(messages: list[Message]) -> list[tuple[int, Turn]]:
    turns: list[tuple[int, Turn]] = []
    for question, answer in zip(messages, messages[1:], strict=False):
        if question.role == "user" and answer.role == "assistant" and answer.content.strip():
            turns.append((question.id, Turn("user", question.content)))
            turns.append((answer.id, Turn("assistant", past_answer(answer.content))))
    return turns


async def load(state: State, runtime: Ctx) -> State:
    ctx = runtime.context
    async with SessionLocal() as db:
        chat = await db.get_one(Chat, ctx.chat_id)
        ctx.summary, ctx.summary_upto = chat.history_summary, chat.summary_upto
        ctx.history = answered_pairs(
            await MessageRepository(db).of_chat(chat.id, after_id=chat.summary_upto)
        )
    if not ctx.history and not ctx.summary:
        # Everything that shapes the answer is in the key, so any change means a new answer.
        models = [(key.provider.name, key.provider.model) for key in ctx.router.keys]
        ctx.cache_key = fingerprint(
            prompts.RULES, prompts.CHART_REMINDER, prompts.DIGEST_RULES, models,
            ctx.user.max_answer_tokens, ctx.kind, ctx.request, ctx.page.url, ctx.page.title,
            ctx.page.text,
        )  # fmt: skip
        if ctx.may_reuse:
            ctx.reused = await ctx.cache.get_answer(ctx.user.id, ctx.cache_key)
    return {}


async def reuse(state: State, runtime: Ctx) -> State:
    ctx = runtime.context
    async with SessionLocal() as db:
        await ctx.on_reserved(db, await ChatRepository(db).lock(ctx.chat_id))
        await db.commit()
    write = get_stream_writer()
    write({"type": "reserved"})
    ctx.citations.citations = ctx.reused["citations"]
    ctx.answer = [ctx.reused["content"]]
    ctx.notice = REUSED
    for citation in ctx.citations.citations:
        write({"type": "citation", "citation": citation})
    write({"type": "delta", "text": ctx.reused["content"]})
    return {"outcome": "ok"}


def after_load(state: State, runtime: Ctx) -> str:
    return "reuse" if runtime.context.reused else "plan"


def history_tokens(turns: list[tuple[int, Turn]]) -> int:
    return sum(estimate_tokens(t.text) for _, t in turns)


def allow_redraw(ctx: TurnContext, cost: int, left: int) -> None:
    if ctx.kind == "question" and prompts.asks_for_chart(ctx.request) and ctx.cost + cost <= left:
        ctx.may_redraw = True
        ctx.cost += cost


async def plan(state: State, runtime: Ctx) -> State:
    ctx = runtime.context
    async with SessionLocal() as db:
        chat = await db.get_one(Chat, ctx.chat_id)
        left = await TokenRepository(db).left(chat, ctx.user.chat_token_limit)
    max_answer = ctx.user.max_answer_tokens
    request_tokens = estimate_tokens(ctx.request)
    if left - max_answer < MIN_PROMPT_TOKENS + request_tokens:
        return {"outcome": "limit_reached"}

    extra = 0
    if history_tokens(ctx.history) > min(HISTORY_TOKENS, left // 8):
        old, ctx.history = ctx.history[:-RECENT_MESSAGES], ctx.history[-RECENT_MESSAGES:]
        condense_cost = min(history_tokens(old), CONDENSE_INPUT_TOKENS) + 1_500
        if old and left > 3 * condense_cost + max_answer + MIN_PROMPT_TOKENS:
            ctx.to_condense = old
            extra += condense_cost
        while ctx.history and history_tokens(ctx.history) > min(HISTORY_TOKENS, left // 8):
            ctx.history = ctx.history[2:]

    cap = min(ctx.prompt_token_cap, left - extra - max_answer)
    fixed = (
        estimate_tokens(prompts.RULES)
        + estimate_tokens(ctx.page.title + ctx.page.url)
        + OVERHEAD_TOKENS
        + request_tokens
        + estimate_tokens(ctx.summary)
        + (prompts.CONDENSE_TOKENS if ctx.to_condense else 0)
        + history_tokens(ctx.history)
    )
    room = cap - fixed
    if room < 500:
        return {"outcome": "limit_reached"}

    page_tokens = estimate_tokens(ctx.page.text)
    if page_tokens <= room:
        ctx.page_input = ctx.page.text
        ctx.cost = extra + fixed + page_tokens + max_answer
        allow_redraw(ctx, fixed + page_tokens + max_answer, left)
        return {"outcome": "ok"}

    if ctx.kind == "summary":
        part_room = ctx.prompt_token_cap - 1_500
        count = math.ceil(page_tokens / part_room)
        digests = count * prompts.DIGEST_TOKENS
        cost = extra + page_tokens + count * 1_500 + digests + fixed + digests + max_answer
        if count <= MAX_PARTS and digests <= room and cost <= left:
            size = math.ceil(len(ctx.page.text) / count)
            text = ctx.page.text
            ctx.parts = [text[i : i + size] for i in range(0, len(text), size)]
            ctx.cost = cost
            return {"outcome": "ok"}

    query = None
    if ctx.kind == "question":
        # A short follow-up such as "why?" needs the question before it to find the right part.
        previous = next((t.text for _, t in reversed(ctx.history) if t.role == "user"), "")
        query = f"{ctx.request}\n{previous}"
    ctx.page_input = select_passages(ctx.page.text, query, room)
    ctx.notice = LONG_PAGE if cap == ctx.prompt_token_cap else LOW_TOKENS
    ctx.cost = extra + fixed + room + max_answer
    allow_redraw(ctx, fixed + room + max_answer, left)
    return {"outcome": "ok"}


async def reserve_tokens(state: State, runtime: Ctx) -> State:
    ctx = runtime.context
    async with SessionLocal() as db:
        chat = await ChatRepository(db).lock(ctx.chat_id)
        if chat is None:
            return {"outcome": "limit_reached"}
        held = await TokenRepository(db).reserve(
            chat, ctx.user.chat_token_limit, ctx.cost, ctx.reservation_s
        )
        if held is None:
            return {"outcome": "limit_reached"}
        await ctx.on_reserved(db, chat)
        await db.commit()
        ctx.reservation_id = held.id
    get_stream_writer()({"type": "reserved"})
    return {}


async def run_quietly(ctx: TurnContext, purpose: str, prompt: Prompt) -> str:
    call = ctx.new_call(purpose)
    async for _ in ctx.router.stream(prompt, call):
        pass
    return call.text


async def condense(state: State, runtime: Ctx) -> State:
    ctx = runtime.context
    lines = [f"{t.role}: {t.text}" for _, t in ctx.to_condense]
    if ctx.summary:
        lines.insert(0, f"Earlier summary: {ctx.summary}")
    text = truncate_to_tokens("\n\n".join(lines), CONDENSE_INPUT_TOKENS)
    prompt = prompts.condense_prompt(text)
    ctx.summary = (await run_quietly(ctx, "condense", prompt)).strip()
    ctx.summary_upto = ctx.to_condense[-1][0]
    return {}


async def digest(state: State, runtime: Ctx) -> State:
    ctx = runtime.context
    write = get_stream_writer()
    notes = []
    for number, part in enumerate(ctx.parts, 1):
        write({"type": "status", "text": f"Reading part {number} of {len(ctx.parts)}"})
        label = f"Part {number} of {len(ctx.parts)}"
        block = prompts.page_block(ctx.page.title, ctx.page.url, part, label)
        prompt = prompts.digest_prompt(block)
        notes.append(f"{label}:\n{await run_quietly(ctx, 'digest', prompt)}")
    ctx.page_input = (
        "These are notes on each part of the page, with exact quotes in double square brackets. "
        "Reuse those quotes as they are.\n\n" + "\n\n".join(notes)
    )
    return {}


async def answer(state: State, runtime: Ctx) -> State:
    ctx = runtime.context
    write = get_stream_writer()

    def show(text: str) -> None:
        for citation in ctx.citations.citations[len(sent) :]:
            sent.append(citation)
            write({"type": "citation", "citation": citation})
        if text:
            ctx.answer.append(text)
            write({"type": "delta", "text": text})

    sent: list[dict] = []
    reminder = prompts.CHART_REMINDER if prompts.mentions_chart(ctx.request) else ""
    call = ctx.new_call("answer")
    async for text in ctx.router.stream(question_prompt(ctx, reminder), call):
        show(ctx.citations.feed(ctx.charts.feed(text)))
    show(ctx.citations.feed(ctx.charts.finish()))
    show(ctx.citations.finish())
    if ctx.may_redraw and not ctx.charts.kept:
        write({"type": "status", "text": "Drawing the chart"})
        await redraw(ctx, show)
    if ctx.charts.dropped:
        ctx.notice = " ".join(filter(None, [ctx.notice, CHART_DROPPED]))
    return {}


def question_prompt(ctx: TurnContext, extra: str) -> Prompt:
    return prompts.answer_prompt(
        prompts.page_block(ctx.page.title, ctx.page.url, ctx.page_input),
        ctx.summary,
        [turn for _, turn in ctx.history],
        f"{ctx.request}\n\n{extra}".strip(),
        ctx.user.max_answer_tokens,
    )


async def redraw(ctx: TurnContext, show: Callable[[str], None]) -> None:
    """Ask once more, for the chart alone, when the answer to a chart request has none."""
    charts = ChartFilter(ctx.page.text)
    prompt = question_prompt(ctx, f"{prompts.CHART_REMINDER}\n\n{prompts.CHART_ONLY}")
    try:
        reply = charts.feed(await run_quietly(ctx, "chart", prompt)) + charts.finish()
    except Exception as exc:
        # The answer itself is complete, so it is kept. The type only: a provider's message
        # could contain page text.
        log.warning("chart redraw failed error=%s", type(exc).__name__)
        return
    if charts.kept:
        ctx.charts = charts
        ctx.answer = [strip_text_drawings("".join(ctx.answer))]
        show("\n\n" + "\n\n".join(chart_blocks(reply)))


def after_plan(state: State) -> str:
    return "reserve" if state.get("outcome") == "ok" else END


def make_next(*steps: tuple[str, Callable[[TurnContext], object]]):
    def choose(state: State, runtime: Ctx) -> str:
        if state.get("outcome") != "ok":
            return END
        return next((name for name, needed in steps if needed(runtime.context)), "answer")

    return choose


def build_graph():
    needs_condense = ("condense", lambda ctx: ctx.to_condense)
    needs_digest = ("digest", lambda ctx: ctx.parts)
    graph = StateGraph(State, context_schema=TurnContext)
    graph.add_node("load", load)
    graph.add_node("reuse", reuse)
    graph.add_node("plan", plan)
    graph.add_node("reserve", reserve_tokens)
    graph.add_node("condense", condense)
    graph.add_node("digest", digest)
    graph.add_node("answer", answer)
    graph.add_edge(START, "load")
    graph.add_conditional_edges("load", after_load, ["reuse", "plan"])
    graph.add_edge("reuse", END)
    graph.add_conditional_edges("plan", after_plan, ["reserve", END])
    graph.add_conditional_edges(
        "reserve", make_next(needs_condense, needs_digest), ["condense", "digest", "answer", END]
    )
    graph.add_conditional_edges("condense", make_next(needs_digest), ["digest", "answer", END])
    graph.add_edge("digest", "answer")
    graph.add_edge("answer", END)
    return graph.compile()


GRAPH = build_graph()
