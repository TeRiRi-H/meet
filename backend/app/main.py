import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.health import router as health_router
from app.core.config import Settings, get_settings
from app.core.db import build_engine, build_session_factory
from app.core.event_bus import InMemoryEventBus
from app.core.exceptions import DomainError
from app.core.logging import configure_logging, get_logger, request_id_ctx
from app.core.rate_limit import InMemorySlidingWindowRateLimiter
from app.core.security import FieldEncryptor

logger = get_logger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logger.info("application_starting", extra={"env": cfg.app_env})
        try:
            yield
        finally:
            await app.state.db_engine.dispose()
            logger.info("application_stopped")

    app = FastAPI(
        title="碰个面 API",
        version=cfg.app_version,
        lifespan=lifespan,
    )
    engine = build_engine(cfg.database_url)
    app.state.settings = cfg
    app.state.db_engine = engine
    app.state.session_factory = build_session_factory(engine)
    app.state.encryptor = FieldEncryptor(cfg.app_secret_key)
    app.state.event_bus = InMemoryEventBus()
    app.state.rate_limiter = InMemorySlidingWindowRateLimiter()

    @app.middleware("http")
    async def attach_request_id(request: Request, call_next):  # type: ignore[no-untyped-def]
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        token = request_id_ctx.set(req_id)
        try:
            response = await call_next(request)
        finally:
            request_id_ctx.reset(token)
        response.headers["X-Request-ID"] = req_id
        return response

    @app.exception_handler(DomainError)
    async def handle_domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}},
        )

    app.include_router(health_router)
    return app


app = create_app()
