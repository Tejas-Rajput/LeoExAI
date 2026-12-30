import logging
from typing import Annotated
from urllib.parse import urlencode

from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import APIRouter, Query, Request, Response, status
from fastapi.responses import RedirectResponse

from app.api.deps import Auth, CurrentSession
from app.core.config import get_settings
from app.core.exceptions import SignInExpired
from app.schemas.auth import CodeExchange, RefreshRequest, TokenPair

log = logging.getLogger("leoex.auth")
router = APIRouter(prefix="/auth", tags=["auth"])

oauth = OAuth()
oauth.register(
    "google",
    client_id=get_settings().google_client_id,
    client_secret=get_settings().google_client_secret.get_secret_value(),
    server_metadata_url=get_settings().google_discovery_url,
    client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
)


def back_to_extension(**params: str) -> RedirectResponse:
    url = f"{get_settings().extension_redirect_url}?{urlencode(params)}"
    return RedirectResponse(url, status_code=302)


@router.get("/google/start", response_class=RedirectResponse, status_code=302)
async def start(
    request: Request,
    code_challenge: Annotated[str, Query(pattern=r"^[A-Za-z0-9_-]{43}$")],
    state: Annotated[str, Query(min_length=16, max_length=200)],
) -> Response:
    settings = get_settings()
    if not settings.google_client_id:
        return back_to_extension(error="google_not_configured", state=state)
    request.session.clear()
    request.session["leoex"] = {"code_challenge": code_challenge, "state": state}
    return await oauth.google.authorize_redirect(
        request, f"{settings.public_url}/auth/google/callback", prompt="select_account"
    )


@router.get("/google/callback", response_class=RedirectResponse, status_code=302)
async def callback(request: Request, auth: Auth) -> Response:
    pending = request.session.get("leoex")
    if not pending:
        raise SignInExpired
    try:
        token = await oauth.google.authorize_access_token(request)
    except OAuthError as exc:
        log.info("google sign-in refused: %s", exc.error)
        return back_to_extension(error="sign_in_refused", state=pending["state"])
    finally:
        request.session.clear()

    claims = token.get("userinfo") or {}
    if not claims.get("sub") or not claims.get("email") or not claims.get("email_verified"):
        return back_to_extension(error="email_not_verified", state=pending["state"])
    code = await auth.finish_google_sign_in(claims, pending["code_challenge"])
    return back_to_extension(code=code, state=pending["state"])


@router.post("/token")
async def exchange(body: CodeExchange, auth: Auth) -> TokenPair:
    return await auth.exchange_code(body.code, body.code_verifier)


@router.post("/refresh")
async def refresh(body: RefreshRequest, auth: Auth) -> TokenPair:
    return await auth.refresh(body.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(current: CurrentSession, auth: Auth) -> None:
    await auth.sign_out(current[1])
