import asyncio
import json
import re
import threading
import time
from urllib.parse import parse_qs, urlencode

import jwt
import uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from jwt.algorithms import RSAAlgorithm

PORT = 9099
BASE = f"http://localhost:{PORT}"


DRAWING = """Visitors rose after the opening.
```chart
{"type": "%s", "title": "Visitors by year", "labels": ["1889", "1890", "1891"],
 "series": [{"name": "Adults", "values": [1200, 1950, 1700]},
            {"name": "Children", "values": [310, 845, null]}]}
```
"""
DRAWING = DRAWING % "bar" + "And as a line." + DRAWING.partition("\n")[2] % "line"
PIE = """Here is the split.
```chart
{"type": "pie", "title": "Visitors in 1889", "labels": ["Adults", "Children"],
 "series": [{"name": "Visitors", "values": [1200, 310]}]}
```
"""


class Fakes:
    def __init__(self) -> None:
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.reset()

    def reset(self) -> None:
        self.email = "owner@example.com"
        self.verified = True
        self.codes: dict[str, str] = {}
        self.calls: list[dict] = []
        self.failures: dict[str, list[tuple[int, dict]]] = {}
        self.reply: str | None = None
        self.chart_reply = "none"
        self.delay = 0.0
        self.break_after: int | None = None
        self.finish = "STOP"
        self.usage = (1000, 50)

    def answer(self, prompt: str) -> str:
        if "must be only chart blocks" in prompt:
            return self.chart_reply
        if self.reply is not None:
            return self.reply
        if "Now a pie" in prompt:
            return PIE
        if "Draw" in prompt:
            return DRAWING
        page = re.search(r"<page_content>(.*?)</page_content>", prompt, re.S)
        body = page.group(1).split("\n\n", 1)[1].strip() if page else ""
        quote = " ".join(re.split(r"\s+", body)[:8])
        return (
            f"Here is the **main point** of the page [[{quote}]]. And one invented [[not there]]."
        )


fakes = Fakes()
app = FastAPI()


@app.get("/.well-known/openid-configuration")
def discovery() -> dict:
    return {
        "issuer": BASE,
        "authorization_endpoint": f"{BASE}/authorize",
        "token_endpoint": f"{BASE}/token",
        "jwks_uri": f"{BASE}/jwks",
        "id_token_signing_alg_values_supported": ["RS256"],
    }


@app.get("/jwks")
def jwks() -> dict:
    public = RSAAlgorithm.to_jwk(fakes.key.public_key(), as_dict=True)
    return {"keys": [public | {"kid": "test", "use": "sig", "alg": "RS256"}]}


@app.get("/authorize")
def authorize(redirect_uri: str, state: str, nonce: str) -> RedirectResponse:
    code = f"code-{len(fakes.codes)}"
    fakes.codes[code] = nonce
    return RedirectResponse(f"{redirect_uri}?{urlencode({'code': code, 'state': state})}")


@app.post("/token")
async def token(request: Request) -> dict:
    code = parse_qs((await request.body()).decode())["code"][0]
    now = int(time.time())
    claims = {
        "iss": BASE, "aud": "test-client", "sub": f"sub-{fakes.email}", "iat": now,
        "exp": now + 600, "nonce": fakes.codes.pop(code), "email": fakes.email,
        "email_verified": fakes.verified, "name": "Test Person",
    }  # fmt: skip
    signed = jwt.encode(claims, fakes.key, algorithm="RS256", headers={"kid": "test"})
    return {"access_token": "x", "token_type": "Bearer", "expires_in": 600, "id_token": signed}


def pieces(text: str) -> list[str]:
    return [text[i : i + 7] for i in range(0, len(text), 7)]


async def stream(text: str, make):
    for i, piece in enumerate(pieces(text)):
        if fakes.break_after is not None and i >= fakes.break_after:
            raise RuntimeError("connection dropped on purpose")
        yield f"data: {json.dumps(make(piece, None))}\n\n"
        await asyncio.sleep(fakes.delay)
    yield f"data: {json.dumps(make('', fakes.usage))}\n\n"


def failure(key: str) -> JSONResponse | None:
    queue = fakes.failures.get(key)
    if queue:
        code, body = queue[0] if len(queue) == 1 else queue.pop(0)
        return JSONResponse(body, status_code=code, headers=body.get("headers"))
    return None


@app.post("/v1/models/{model}:streamGenerateContent")
async def gemini(model: str, request: Request):
    body = await request.json()
    key = request.headers["x-goog-api-key"]
    fakes.calls.append({"provider": "gemini", "key": key, "model": model, "body": body})
    if failed := failure(key):
        return failed
    prompt = "\n".join(p["text"] for c in body["contents"] for p in c["parts"])

    def make(piece, usage):
        candidate = {"content": {"role": "model", "parts": [{"text": piece}]}, "index": 0}
        if usage is None:
            return {"candidates": [candidate]}
        candidate["finishReason"] = fakes.finish
        counts = {"promptTokenCount": usage[0], "candidatesTokenCount": usage[1] - 10,
                  "thoughtsTokenCount": 10, "totalTokenCount": sum(usage)}  # fmt: skip
        return {"candidates": [candidate], "usageMetadata": counts}

    return StreamingResponse(stream(fakes.answer(prompt), make), media_type="text/event-stream")


@app.post("/v1/chat/completions")
async def mistral(request: Request):
    body = await request.json()
    key = request.headers["authorization"].removeprefix("Bearer ")
    fakes.calls.append({"provider": "mistral", "key": key, "model": body["model"], "body": body})
    if failed := failure(key):
        return failed
    prompt = "\n".join(m["content"] for m in body["messages"][1:])

    def make(piece, usage):
        choice = {"index": 0, "delta": {"role": "assistant", "content": piece}}
        choice["finish_reason"] = "stop" if usage else None
        event = {"id": "1", "object": "chat.completion.chunk", "created": 1,
                 "model": body["model"], "choices": [choice]}  # fmt: skip
        if usage:
            event["usage"] = {"prompt_tokens": usage[0], "completion_tokens": usage[1],
                              "total_tokens": sum(usage)}  # fmt: skip
        return event

    return StreamingResponse(stream(fakes.answer(prompt), make), media_type="text/event-stream")


def serve_in_background() -> uvicorn.Server:
    server = uvicorn.Server(uvicorn.Config(app, port=PORT, log_level="critical"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    return server


if __name__ == "__main__":
    fakes.delay = 0.05
    uvicorn.run(app, port=PORT)
