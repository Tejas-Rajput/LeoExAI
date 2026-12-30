from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, Protocol
from zoneinfo import ZoneInfo

import httpx2
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from mistralai.client import Mistral
from mistralai.client.errors import MistralError

from app.ai.prompts import Prompt

FailureKind = Literal["rate_limit", "quota", "invalid_key", "unavailable", "rejected"]


class ProviderError(Exception):
    def __init__(self, kind: FailureKind, retry_after: float | None = None, detail: str = ""):
        super().__init__(kind)
        self.kind = kind
        self.retry_after = retry_after
        self.detail = detail  # a status code or reason, never prompt text


@dataclass(frozen=True)
class Chunk:
    text: str = ""
    input_tokens: int | None = None
    output_tokens: int | None = None
    finish: Literal["stop", "length", "blocked"] | None = None


class Provider(Protocol):
    name: str
    model: str

    def stream(self, prompt: Prompt) -> AsyncIterator[Chunk]: ...


def seconds_to_pacific_midnight() -> float:
    """Gemini's daily limits reset at midnight Pacific time."""
    now = datetime.now(ZoneInfo("America/Los_Angeles"))
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(60.0, (tomorrow - now).total_seconds())


def classify_gemini(exc: genai_errors.APIError) -> ProviderError:
    body = exc.details if isinstance(exc.details, dict) else {}
    error = body.get("error", body)
    details = error.get("details") if isinstance(error, dict) else None
    details = [d for d in details or [] if isinstance(d, dict)]
    code = exc.code or 0
    if code == 429:
        delay = None
        daily = False
        for item in details:
            if "retryDelay" in item:
                try:
                    delay = float(str(item["retryDelay"]).rstrip("s"))
                except ValueError:
                    pass
            for violation in item.get("violations") or []:
                daily = daily or "PerDay" in str(violation.get("quotaId", ""))
        if daily:
            return ProviderError("quota", seconds_to_pacific_midnight(), "429 daily")
        return ProviderError("rate_limit", delay, "429")
    if code in (401, 403) or any(d.get("reason") == "API_KEY_INVALID" for d in details):
        return ProviderError("invalid_key", detail=str(code))
    if code == 402:
        return ProviderError("quota", 3600, "402")
    if code >= 500 or code == 408:
        return ProviderError("unavailable", detail=str(code))
    return ProviderError("rejected", detail=str(code))


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str, base_url: str | None = None):
        self.model = model
        self._client = genai.Client(
            api_key=api_key,
            vertexai=False,
            http_options=genai_types.HttpOptions(
                base_url=base_url, retry_options=genai_types.HttpRetryOptions(attempts=1)
            ),
        )

    async def stream(self, prompt: Prompt) -> AsyncIterator[Chunk]:
        contents = [
            genai_types.Content(
                role="user" if turn.role == "user" else "model",
                parts=[genai_types.Part(text=turn.text)],
            )
            for turn in prompt.turns
        ]
        config = genai_types.GenerateContentConfig(
            system_instruction=prompt.system,
            max_output_tokens=prompt.max_output_tokens,
            # Thinking is billed as output, so it is kept as small as the model allows.
            thinking_config=genai_types.ThinkingConfig(
                thinking_level=genai_types.ThinkingLevel.MINIMAL
            ),
        )
        try:
            stream = await self._client.aio.models.generate_content_stream(
                model=self.model, contents=contents, config=config
            )
            async for part in stream:
                yield self._chunk(part)
        except genai_errors.APIError as exc:
            raise classify_gemini(exc) from exc
        except httpx2.HTTPError as exc:
            raise ProviderError("unavailable", detail=type(exc).__name__) from exc

    @staticmethod
    def _chunk(part: genai_types.GenerateContentResponse) -> Chunk:
        text, finish = "", None
        if part.prompt_feedback and part.prompt_feedback.block_reason:
            finish = "blocked"
        if part.candidates:
            candidate = part.candidates[0]
            for piece in (candidate.content.parts if candidate.content else None) or []:
                if piece.text and not piece.thought:
                    text += piece.text
            reason = candidate.finish_reason.name if candidate.finish_reason else None
            if reason == "MAX_TOKENS":
                finish = "length"
            elif reason == "STOP":
                finish = "stop"
            elif reason and reason != "FINISH_REASON_UNSPECIFIED":
                finish = "blocked"
        usage = part.usage_metadata
        if usage is None:
            return Chunk(text, finish=finish)
        output = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
        return Chunk(text, usage.prompt_token_count, output, finish)


def classify_mistral(exc: MistralError) -> ProviderError:
    code = exc.status_code
    try:
        delay = float(exc.headers.get("retry-after", ""))
    except ValueError:
        delay = None
    if code == 429:
        return ProviderError("rate_limit", delay, "429")
    if code == 402:
        return ProviderError("quota", delay or 3600, "402")
    if code in (401, 403):
        return ProviderError("invalid_key", detail=str(code))
    if code >= 500 or code == 408:
        return ProviderError("unavailable", detail=str(code))
    return ProviderError("rejected", detail=str(code))


class MistralProvider:
    name = "mistral"

    def __init__(self, api_key: str, model: str, base_url: str | None = None):
        self.model = model
        self._client = Mistral(api_key=api_key, server_url=base_url)

    async def stream(self, prompt: Prompt) -> AsyncIterator[Chunk]:
        messages = [{"role": "system", "content": prompt.system}]
        messages += [{"role": turn.role, "content": turn.text} for turn in prompt.turns]
        try:
            stream = await self._client.chat.stream_async(
                model=self.model,
                messages=messages,
                max_tokens=prompt.max_output_tokens,
                reasoning_effort="none",
            )
            async with stream:
                async for event in stream:
                    yield self._chunk(event.data)
        except MistralError as exc:
            raise classify_mistral(exc) from exc
        except httpx2.HTTPError as exc:
            raise ProviderError("unavailable", detail=type(exc).__name__) from exc

    @staticmethod
    def _chunk(data) -> Chunk:
        text, finish = "", None
        if data.choices:
            choice = data.choices[0]
            content = choice.delta.content
            if isinstance(content, str):
                text = content
            elif isinstance(content, list):
                text = "".join(c.text for c in content if getattr(c, "type", "") == "text")
            reason = str(choice.finish_reason) if choice.finish_reason else None
            if reason in ("length", "model_length"):
                finish = "length"
            elif reason:
                finish = "stop"
        if data.usage is None:
            return Chunk(text, finish=finish)
        return Chunk(text, data.usage.prompt_tokens, data.usage.completion_tokens, finish)
