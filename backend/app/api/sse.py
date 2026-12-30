import asyncio
import json
from collections.abc import AsyncIterator

PING_S = 15


async def as_sse(events: AsyncIterator[dict]) -> AsyncIterator[str]:
    pending: asyncio.Task | None = None
    try:
        while True:
            pending = pending or asyncio.ensure_future(anext(events, None))
            done, _ = await asyncio.wait([pending], timeout=PING_S)
            if not done:
                yield ": ping\n\n"
                continue
            event, pending = pending.result(), None
            if event is None:
                return
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
    finally:
        if pending is not None:
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
        await events.aclose()
