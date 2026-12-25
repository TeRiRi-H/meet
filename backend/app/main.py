import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.agent.llm_client import OpenAICompatibleClient
from app.agent.patcher import AgentPatcher
from app.api.admin import router as admin_router
from app.api.cities import router as cities_router
from app.api.collab import router as collab_router
from app.api.demo import router as demo_router
from app.api.gatherings import router as gatherings_router
from app.api.health import router as health_router
from app.api.memory import router as memory_router
from app.api.weather import router as weather_router
from app.core.config import Settings, get_settings
from app.core.db import build_engine, build_session_factory
from app.core.event_bus import InMemoryEventBus
from app.core.exceptions import DomainError
from app.core.logging import configure_logging, get_logger, request_id_ctx
from app.core.rate_limit import InMemorySlidingWindowRateLimiter
from app.core.security import FieldEncryptor
from app.providers.city_hubs import CityHubRegistry
from app.providers.factory import build_providers
from app.services.collaboration import CollaborationService
from app.services.gathering import GatheringService
from app.services.memory import MemoryService
from app.services.privacy import PrivacyProjector
from app.services.weather import WeatherAnalysisService
from app.workers.cleanup import run_daily_cleanup

logger = get_logger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logger.info("application_starting", extra={"env": cfg.app_env})
        scheduler: AsyncIOScheduler | None = None
        if cfg.enable_cleanup_scheduler:
            scheduler = AsyncIOScheduler()
            scheduler.add_job(
                run_daily_cleanup,
                "cron",
                hour=3,
                minute=0,
                args=[app.state.session_factory],
                id="daily_privacy_and_cache_cleanup",
                replace_existing=True,
            )
            scheduler.start()
        try:
            yield
        finally:
            if scheduler is not None:
                scheduler.shutdown(wait=False)
            await app.state.db_engine.dispose()
            logger.info("application_stopped")

    app = FastAPI(
        title="碰个面 API",
        version=cfg.app_version,
        lifespan=lifespan,
    )
    engine = build_engine(cfg.database_url)
    session_factory = build_session_factory(engine)
    encryptor = FieldEncryptor(cfg.app_secret_key)
    event_bus = InMemoryEventBus()
    rate_limiter = InMemorySlidingWindowRateLimiter()
    city_hubs = CityHubRegistry(cities=cfg.default_city_list)
    providers = build_providers(cfg, city_hubs, session_factory=session_factory)
    llm_client = OpenAICompatibleClient(
        cfg.llm_base_url,
        cfg.llm_api_key,
        cfg.llm_model,
        timeout_seconds=cfg.llm_timeout_seconds,
    )
    agent_patcher = AgentPatcher(llm_client)

    app.state.settings = cfg
    app.state.db_engine = engine
    app.state.session_factory = session_factory
    app.state.encryptor = encryptor
    app.state.event_bus = event_bus
    app.state.rate_limiter = rate_limiter
    app.state.city_hubs = city_hubs
    app.state.providers = providers
    app.state.llm_client = llm_client
    app.state.agent_patcher = agent_patcher
    gathering_service = GatheringService(
        encryptor=encryptor,
        city_hubs=city_hubs,
        providers=providers,
        event_bus=event_bus,
        agent_patcher=agent_patcher,
    )
    privacy_projector = PrivacyProjector(encryptor, gathering_service)
    collaboration_service = CollaborationService(
        encryptor=encryptor,
        gathering_service=gathering_service,
        privacy_projector=privacy_projector,
        event_bus=event_bus,
    )
    app.state.gathering_service = gathering_service
    app.state.privacy_projector = privacy_projector
    app.state.collaboration_service = collaboration_service
    app.state.weather_service = WeatherAnalysisService(
        encryptor=encryptor,
        city_hubs=city_hubs,
        providers=providers,
        gathering_service=gathering_service,
    )
    app.state.memory_service = MemoryService(encryptor=encryptor)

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
    app.include_router(demo_router)
    app.include_router(cities_router)
    app.include_router(gatherings_router)
    app.include_router(collab_router)
    app.include_router(weather_router)
    app.include_router(memory_router)
    app.include_router(admin_router)
    return app


app = create_app()
