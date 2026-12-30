import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import aclosing
from dataclasses import dataclass, field

from app.ai.prompts import Prompt
from app.ai.providers import Chunk, GeminiProvider, MistralProvider, Provider, ProviderError
from app.ai.text import estimate_tokens
from app.core.cache import Cache, fingerprint
from app.core.config import Settings, split_keys

log = logging.getLogger("leoex.router")

BRIEF_WAIT_S = 5
OUTAGE_REST_S = 30
RATE_LIMIT_REST_S = 60
INVALID_KEY_REST_S = 300
MAX_REST_S = 3600


@dataclass
class Key:
    label: str
    provider: Provider
    id: str


@dataclass
class Call:
    purpose: str
    provider: str = ""
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    estimated: bool = True
    finish: str | None = None
    text_parts: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "".join(self.text_parts)

    @property
    def started(self) -> bool:
        return bool(self.provider)

    def record(self, chunk: Chunk) -> None:
        if chunk.text:
            self.text_parts.append(chunk.text)
        if chunk.finish:
            self.finish = chunk.finish
        if chunk.input_tokens:
            self.input_tokens = chunk.input_tokens
            self.output_tokens = chunk.output_tokens or 0
            self.estimated = False

    def close(self) -> None:
        """An answer that was cut off may lack the provider's final count."""
        if self.finish is None or self.estimated:
            self.output_tokens = max(self.output_tokens, estimate_tokens(self.text))
            self.estimated = True


class NoKeyAvailable(Exception):
    def __init__(self, configured: bool, retry_after: float | None):
        super().__init__("no AI key is available")
        self.configured = configured
        self.retry_after = retry_after


class AnswerInterrupted(Exception):
    pass


class KeyRouter:
    def __init__(self, keys: list[Key], cache: Cache, first_token_s: float, idle_s: float):
        self.keys = keys
        self._cache = cache
        self._first_token_s = first_token_s
        self._idle_s = idle_s

    @classmethod
    def from_settings(cls, s: Settings, cache: Cache) -> "KeyRouter":
        gemini, mistral = split_keys(s.gemini_api_keys), split_keys(s.mistral_api_keys)
        providers: list[Provider] = [
            *(GeminiProvider(k, s.gemini_model, s.gemini_base_url) for k in gemini),
            *(MistralProvider(k, s.mistral_model, s.mistral_base_url) for k in mistral),
        ]
        labels = [f"gemini-{i}" for i in range(1, len(gemini) + 1)]
        labels += [f"mistral-{i}" for i in range(1, len(mistral) + 1)]
        ids = [fingerprint(k) for k in (*gemini, *mistral)]
        keys = [Key(*parts) for parts in zip(labels, providers, ids, strict=True)]
        return cls(keys, cache, s.first_token_timeout_s, s.idle_timeout_s)

    async def stream(self, prompt: Prompt, call: Call) -> AsyncIterator[str]:
        failed_providers: set[str] = set()
        resting = await self._cache.rest_left([key.id for key in self.keys])
        for key in self.keys:
            if resting[key.id] > 0:
                continue
            if key.provider.name in failed_providers:
                continue
            for attempt in (1, 2):
                try:
                    async with aclosing(self._attempt(key, prompt, call)) as texts:
                        async for text in texts:
                            yield text
                    return
                except ProviderError as exc:
                    log.warning("key=%s failure=%s detail=%s started=%s attempt=%d",
                                key.label, exc.kind, exc.detail, call.started, attempt)  # fmt: skip
                    if call.started:
                        raise AnswerInterrupted from exc
                    if not await self._retry_same_key(key, exc, attempt, failed_providers):
                        break
        left = await self._cache.rest_left([key.id for key in self.keys])
        waits = [seconds for seconds in left.values() if seconds > 0]
        raise NoKeyAvailable(bool(self.keys), min(waits) if waits else None)

    async def _rest(self, key: Key, seconds: float) -> None:
        # At most an hour, so a key works again soon after its limit is raised.
        await self._cache.rest_key(key.id, min(seconds, MAX_REST_S))

    async def _retry_same_key(
        self, key: Key, exc: ProviderError, attempt: int, failed_providers: set[str]
    ) -> bool:
        match exc.kind:
            case "rate_limit":
                brief = exc.retry_after is not None and exc.retry_after <= BRIEF_WAIT_S
                if brief and attempt == 1:
                    await asyncio.sleep(exc.retry_after or 0)
                    return True
                await self._rest(key, exc.retry_after or RATE_LIMIT_REST_S)
            case "quota":
                await self._rest(key, exc.retry_after or MAX_REST_S)
            case "invalid_key":
                log.error("key=%s was refused by the provider. Check it in .env", key.label)
                await self._rest(key, INVALID_KEY_REST_S)
            case "unavailable":
                if attempt == 1:
                    return True
                failed_providers.add(key.provider.name)
                for other in self.keys:
                    if other.provider.name == key.provider.name:
                        await self._rest(other, OUTAGE_REST_S)
            case "rejected":
                failed_providers.add(key.provider.name)
        return False

    async def _attempt(self, key: Key, prompt: Prompt, call: Call) -> AsyncIterator[str]:
        async with aclosing(key.provider.stream(prompt)) as chunks:
            while True:
                limit = self._idle_s if call.started else self._first_token_s
                try:
                    async with asyncio.timeout(limit):
                        chunk = await anext(chunks)
                except StopAsyncIteration:
                    break
                except TimeoutError as exc:
                    raise ProviderError("unavailable", detail="timeout") from exc
                if not call.started:
                    call.provider, call.model = key.provider.name, key.provider.model
                    call.input_tokens = estimate_tokens(prompt.system) + sum(
                        estimate_tokens(t.text) for t in prompt.turns
                    )
                call.record(chunk)
                if chunk.text:
                    yield chunk.text
        if not call.started:
            raise ProviderError("unavailable", detail="empty")
