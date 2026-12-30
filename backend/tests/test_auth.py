import asyncio

from tests.conftest import bearer, google_redirect, sign_in
from tests.fakes import fakes

VERIFIER = "v" * 50


async def test_sign_in_sets_limits_for_owner_and_new_users(http):
    owner = await http.get("/me", headers=bearer(await sign_in(http, "Owner@example.com")))
    other = await http.get("/me", headers=bearer(await sign_in(http, "new@example.com")))
    assert (owner.json()["chat_token_limit"], owner.json()["max_answer_tokens"]) == (
        1_000_000,
        4000,
    )
    assert (other.json()["chat_token_limit"], other.json()["max_answer_tokens"]) == (200_000, 2000)


async def test_state_comes_back_to_the_extension(http):
    result = await google_redirect(http, VERIFIER, state="my-own-state-value-1")
    assert result["state"] == "my-own-state-value-1"


async def test_code_needs_the_right_verifier_and_works_once(http):
    code = (await google_redirect(http, VERIFIER))["code"]
    wrong = await http.post("/auth/token", json={"code": code, "code_verifier": "w" * 50})
    after = await http.post("/auth/token", json={"code": code, "code_verifier": VERIFIER})
    assert (wrong.status_code, after.status_code) == (400, 400)

    code = (await google_redirect(http, VERIFIER))["code"]
    body = {"code": code, "code_verifier": VERIFIER}
    both = await asyncio.gather(*(http.post("/auth/token", json=body) for _ in range(2)))
    assert sorted(r.status_code for r in both) == [200, 400]


async def test_unverified_email_is_refused(http):
    fakes.verified = False
    assert (await google_redirect(http, VERIFIER))["error"] == "email_not_verified"


async def test_callback_without_a_started_sign_in_is_refused(http):
    reply = await http.get("/auth/google/callback", params={"code": "x", "state": "y"})
    assert reply.status_code == 400


async def test_refresh_rotates_and_reuse_ends_the_session(http):
    first = await sign_in(http, "a@example.com")
    reply = await http.post("/auth/refresh", json={"refresh_token": first["refresh_token"]})
    second = reply.json()
    assert second["refresh_token"] != first["refresh_token"]
    assert (await http.get("/me", headers=bearer(second))).status_code == 200

    reused = await http.post("/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert reused.status_code == 401
    assert (await http.get("/me", headers=bearer(second))).status_code == 401
    again = await http.post("/auth/refresh", json={"refresh_token": second["refresh_token"]})
    assert again.status_code == 401


async def test_logout_works_at_once(http):
    tokens = await sign_in(http, "a@example.com")
    assert (await http.post("/auth/logout", headers=bearer(tokens))).status_code == 204
    assert (await http.get("/me", headers=bearer(tokens))).status_code == 401
    refreshed = await http.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 401


async def test_bad_tokens_are_refused(http):
    for token in ("", "x", "a.b.c"):
        reply = await http.get("/me", headers={"Authorization": f"Bearer {token}"})
        assert reply.status_code == 401
    for token in ("x", "not-a-uuid.secret"):
        reply = await http.post("/auth/refresh", json={"refresh_token": token})
        assert reply.status_code == 401
