import hashlib
import json
import logging
import time
import uuid
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError

log = logging.getLogger("leoex.cache")
FAILURES = (RedisError, OSError, TimeoutError)


def fingerprint(*parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


class Cache:
    def __init__(self, url: str, answer_ttl_s: int) -> None:
        self._redis = Redis.from_url(
            url, decode_responses=True, socket_connect_timeout=0.5, socket_timeout=1
        )
        self._answer_ttl_s = answer_ttl_s
        self._questions: dict[str, int] = {}
        self._resting: dict[str, float] = {}

    async def close(self) -> None:
        await self._redis.aclose()

    @staticmethod
    def _failed(action: str, exc: Exception) -> None:
        log.warning("redis failed action=%s error=%s", action, type(exc).__name__)

    async def get_answer(self, user_id: uuid.UUID, key: str) -> dict[str, Any] | None:
        try:
            found = await self._redis.get(f"answer:{user_id}:{key}")
        except FAILURES as exc:
            self._failed("get_answer", exc)
            return None
        return json.loads(found) if found else None

    async def save_answer(self, user_id: uuid.UUID, key: str, answer: dict[str, Any]) -> None:
        if self._answer_ttl_s <= 0:
            return
        try:
            await self._redis.set(
                f"answer:{user_id}:{key}", json.dumps(answer), ex=self._answer_ttl_s
            )
        except FAILURES as exc:
            self._failed("save_answer", exc)

    async def forget_answers(self, user_id: uuid.UUID) -> None:
        try:
            async for key in self._redis.scan_iter(f"answer:{user_id}:*", count=500):
                await self._redis.delete(key)
        except FAILURES as exc:
            self._failed("forget_answers", exc)

    async def allow_question(self, user_id: uuid.UUID, per_minute: int) -> bool:
        key = f"questions:{user_id}:{int(time.time() // 60)}"
        try:
            async with self._redis.pipeline(transaction=True) as pipe:
                asked, _ = await pipe.incr(key).expire(key, 120).execute()
        except FAILURES as exc:
            self._failed("allow_question", exc)
            minute = key.rsplit(":", 1)[1]
            self._questions = {k: n for k, n in self._questions.items() if k.endswith(minute)}
            asked = self._questions[key] = self._questions.get(key, 0) + 1
        return asked <= per_minute

    async def rest_key(self, key_id: str, seconds: float) -> None:
        self._resting[key_id] = max(self._resting.get(key_id, 0), time.monotonic() + seconds)
        try:
            await self._redis.set(f"resting:{key_id}", "1", px=max(1, int(seconds * 1000)))
        except FAILURES as exc:
            self._failed("rest_key", exc)

    async def rest_left(self, key_ids: list[str]) -> dict[str, float]:
        now = time.monotonic()
        left = {key_id: max(0.0, self._resting.get(key_id, 0) - now) for key_id in key_ids}
        if not key_ids:
            return left
        try:
            async with self._redis.pipeline(transaction=False) as pipe:
                for key_id in key_ids:
                    pipe.pttl(f"resting:{key_id}")
                for key_id, ms in zip(key_ids, await pipe.execute(), strict=True):
                    left[key_id] = max(left[key_id], ms / 1000)
        except FAILURES as exc:
            self._failed("rest_left", exc)
        return left

    async def clear(self) -> None:
        self._questions.clear()
        self._resting.clear()
        await self._redis.flushdb()
