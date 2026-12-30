import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from app.ai.key_router import KeyRouter
from app.api.errors import add_error_handlers
from app.api.router import api_router
from app.core.cache import Cache
from app.core.config import get_settings
from app.core.logging import set_up_logging
from app.core.middleware import BodyLimit, RequestLog
from app.services.answers import AnswerService

log = logging.getLogger("leoex")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    cache = Cache(settings.redis_url, int(settings.answer_cache_hours * 3600))
    keys = KeyRouter.from_settings(settings, cache)
    app.state.cache = cache
    app.state.answers = AnswerService(keys, cache)
    labels = [key.label for key in keys.keys]
    log.info("ready environment=%s ai_keys=%s", settings.environment, labels or "none")
    yield
    await app.state.answers.shutdown()
    await cache.close()


def create_app() -> FastAPI:
    settings = get_settings()
    set_up_logging()
    app = FastAPI(
        title="LeoExAI API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )
    app.add_middleware(BodyLimit)
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret.get_secret_value(),
        session_cookie="leoex_sign_in",
        max_age=600,
        same_site="lax",
        https_only=settings.is_production,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.extension_origin],
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.add_middleware(RequestLog)
    add_error_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
