import pytest

from app.main import app
from tests.conftest import ask, new_chat
from tests.fakes import fakes


def gemini_429(delay: str, quota: str = "PerMinute") -> tuple[int, dict]:
    details = [
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
         "violations": [{"quotaId": f"GenerateRequests{quota}PerProject"}]},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay},
    ]  # fmt: skip
    error = {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "slow", "details": details}
    return 429, {"error": error}


BAD_KEY = (
    400,
    {"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "bad",
               "details": [{"reason": "API_KEY_INVALID"}]}},
)  # fmt: skip
DOWN = (503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "down"}})
OK = object()


def keys():
    return {key.label: key for key in app.state.answers.keys.keys}


async def rest_left(label: str) -> float:
    key_id = keys()[label].id
    return (await app.state.cache.rest_left([key_id]))[key_id]


def used() -> list[str]:
    return [call["key"] for call in fakes.calls]


async def test_invalid_key_rests_and_the_next_one_answers(owner):
    fakes.failures = {"gem-a": [BAD_KEY]}
    chat_id = await new_chat(owner)
    assert (await ask(owner, chat_id))[-1]["message"]["status"] == "complete"
    await ask(owner, chat_id)
    assert used() == ["gem-a", "gem-b", "gem-b"]
    assert 290 < await rest_left("gemini-1") <= 300


async def test_long_rate_limit_moves_on(owner):
    fakes.failures = {"gem-a": [gemini_429("40s")], "gem-b": [gemini_429("40s")]}
    done = (await ask(owner, await new_chat(owner)))[-1]
    assert used() == ["gem-a", "gem-b", "mis-a"]
    assert done["message"]["model"] == "mistral-small-2603"
    assert done["message"]["citations"] and done["tokens_used"] == 1050
    assert 30 < await rest_left("gemini-1") <= 40


async def test_daily_quota_rests_the_key_for_longer(owner):
    fakes.failures = {"gem-a": [gemini_429("5s", "PerDay")]}
    await ask(owner, await new_chat(owner))
    assert used() == ["gem-a", "gem-b"]
    assert await rest_left("gemini-1") >= 59


async def test_brief_rate_limit_waits_and_uses_the_same_key(owner, monkeypatch):
    provider = keys()["gemini-1"].provider
    original, tries = provider.stream, []

    async def flaky(prompt):
        from app.ai.providers import ProviderError

        tries.append(1)
        if len(tries) == 1:
            raise ProviderError("rate_limit", 0.1)
        async for chunk in original(prompt):
            yield chunk

    monkeypatch.setattr(provider, "stream", flaky)
    assert (await ask(owner, await new_chat(owner)))[-1]["message"]["status"] == "complete"
    assert len(tries) == 2 and used() == ["gem-a"]


async def test_outage_retries_once_then_uses_the_other_provider(owner):
    fakes.failures = {"gem-a": [DOWN]}
    done = (await ask(owner, await new_chat(owner)))[-1]
    assert used() == ["gem-a", "gem-a", "mis-a"]
    assert done["message"]["model"] == "mistral-small-2603"


async def test_failure_after_the_start_keeps_the_partial_answer(owner):
    fakes.break_after = 3
    chat_id = await new_chat(owner)
    done = (await ask(owner, chat_id))[-1]
    assert done["message"]["status"] == "failed" and done["message"]["content"]
    assert "Retry" in done["message"]["notice"]
    assert used() == ["gem-a"]
    assert done["tokens_used"] > 0


async def test_when_everything_fails_the_user_is_told(owner):
    fakes.failures = {
        "gem-a": [DOWN], "gem-b": [DOWN], "mis-a": [(401, {"message": "Unauthorized"})]
    }  # fmt: skip
    done = (await ask(owner, await new_chat(owner)))[-1]
    assert done["message"]["status"] == "failed" and done["tokens_used"] == 0
    assert "busy" in done["message"]["notice"]
    assert await rest_left("mistral-1") > 0


async def test_no_keys_configured(owner, monkeypatch):
    monkeypatch.setattr(app.state.answers.keys, "keys", [])
    done = (await ask(owner, await new_chat(owner)))[-1]
    assert "No AI key is set up" in done["message"]["notice"]


async def test_mistral_gets_alternating_roles_and_a_system_message(owner):
    for key in app.state.answers.keys.keys:
        if key.provider.name == "gemini":
            await app.state.cache.rest_key(key.id, 60)
    chat_id = await new_chat(owner)
    await ask(owner, chat_id, "One?")
    await ask(owner, chat_id, "Two?")
    roles = [m["role"] for m in fakes.calls[-1]["body"]["messages"]]
    assert roles == ["system", "user", "assistant", "user"]


@pytest.mark.parametrize(
    ("finish", "status", "words"),
    [("MAX_TOKENS", "complete", "length limit"), ("SAFETY", "failed", "declined")],
)
async def test_unusual_endings_are_explained(owner, finish, status, words):
    fakes.finish = finish
    message = (await ask(owner, await new_chat(owner)))[-1]["message"]
    assert message["status"] == status and words in message["notice"]


async def test_gemini_request_uses_minimal_thinking_and_the_answer_cap(owner):
    await ask(owner, await new_chat(owner))
    config = fakes.calls[-1]["body"]["generationConfig"]
    assert config["maxOutputTokens"] == 4000
    assert config["thinkingConfig"] == {"thinking_level": "MINIMAL"}


async def test_unreachable_provider_counts_as_an_outage(owner):
    from app.ai.providers import GeminiProvider

    key = keys()["gemini-1"]
    original = key.provider
    key.provider = GeminiProvider("x", "gemini-3.5-flash-lite", "http://localhost:1")
    try:
        done = (await ask(owner, await new_chat(owner)))[-1]
    finally:
        key.provider = original
    assert done["message"]["model"] == "mistral-small-2603"
