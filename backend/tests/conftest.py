import base64
import hashlib
import json
import os
import secrets
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

SCHEMA = Path(__file__).parents[1] / "schema.sql"
EXTENSION_ID = "abcdefghijklmnopabcdefghijklmnop"
os.environ.update(
    ENVIRONMENT="local",
    PUBLIC_URL="http://localhost:8000",
    DATABASE_URL=os.environ.get(
        "TEST_DATABASE_URL", "postgresql+asyncpg://leoex:leoex@localhost:5432/leoex_test"
    ),
    REDIS_URL=os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15"),
    SESSION_SECRET="test-secret-" + "x" * 40,
    EXTENSION_ID=EXTENSION_ID,
    GOOGLE_CLIENT_ID="test-client",
    GOOGLE_CLIENT_SECRET="test-client-secret",
    GOOGLE_DISCOVERY_URL="http://localhost:9099/.well-known/openid-configuration",
    GEMINI_API_KEYS="gem-a,gem-b",
    MISTRAL_API_KEYS="mis-a",
    GEMINI_BASE_URL="http://localhost:9099",
    MISTRAL_BASE_URL="http://localhost:9099",
    GEMINI_MODEL="gemini-3.5-flash-lite",
    MISTRAL_MODEL="mistral-small-2603",
    OWNER_EMAILS="owner@example.com",
    REQUESTS_PER_MINUTE="1000",
    NO_PROXY="localhost,127.0.0.1",
    no_proxy="localhost,127.0.0.1",
)

import httpx2  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402
from tests.fakes import fakes, serve_in_background  # noqa: E402

PAGE = {
    "url": "https://example.com/tower",
    "title": "The Tower",
    "text": "The tower was opened to the public in May 1889. It is 330 metres tall.\n"
    "Around seven million people visit it every year.",
}


@pytest.fixture(scope="session")
async def running():
    assert get_settings().database_url.endswith("_test"), "tests erase their database"
    server = serve_in_background()
    async with engine.begin() as connection:
        await connection.execute(text("DROP SCHEMA public CASCADE"))
        await connection.execute(text("CREATE SCHEMA public"))
        raw = await connection.get_raw_connection()
        await raw.driver_connection.execute(SCHEMA.read_text(encoding="utf-8"))
    async with app.router.lifespan_context(app):
        yield
    server.should_exit = True
    await engine.dispose()


@pytest.fixture(autouse=True)
async def clean(running):
    fakes.reset()
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE users CASCADE"))
    await app.state.cache.clear()


@pytest.fixture
async def http():
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://localhost:8000") as client:
        yield client


async def google_redirect(http, verifier: str, state: str = "s" * 20) -> dict[str, str]:
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    params = {"code_challenge": challenge.rstrip(b"=").decode(), "state": state}
    started = await http.get("/auth/google/start", params=params)
    assert started.status_code == 302, started.text
    async with httpx2.AsyncClient() as browser:
        at_google = await browser.get(started.headers["location"])
    back = await http.get(at_google.headers["location"])
    assert back.status_code == 302, back.text
    target = back.headers["location"]
    assert target.startswith(f"https://{EXTENSION_ID}.chromiumapp.org/?")
    return {k: v[0] for k, v in parse_qs(urlsplit(target).query).items()}


async def sign_in(http, email: str) -> dict:
    fakes.email = email
    verifier = secrets.token_urlsafe(48)
    result = await google_redirect(http, verifier)
    reply = await http.post("/auth/token", json={"code": result["code"], "code_verifier": verifier})
    assert reply.status_code == 200, reply.text
    return reply.json()


def bearer(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


@pytest.fixture
async def owner(http):
    http.headers.update(bearer(await sign_in(http, "owner@example.com")))
    return http


async def new_chat(http) -> str:
    reply = await http.post("/chats", json={"page_url": PAGE["url"], "page_title": PAGE["title"]})
    assert reply.status_code == 201, reply.text
    return reply.json()["id"]


async def ask(http, chat_id: str, text: str = "How tall is it?", **more) -> list[dict]:
    body = {"action": "ask", "text": text, "page": PAGE} | more
    reply = await http.post(f"/chats/{chat_id}/messages", json=body)
    assert reply.status_code == 200, reply.text
    return [json.loads(x[6:]) for x in reply.text.split("\n\n") if x.startswith("data: ")]
