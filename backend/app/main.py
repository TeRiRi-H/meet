import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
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

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        field_labels = {
            "budget_max": "人均预算",
            "max_commute_min": "预期通勤时间",
            "origin": "出发地",
            "origin_label": "出发地名称",
            "origin_lng": "出发地位置",
            "origin_lat": "出发地位置",
            "target_time": "开饭时间",
            "earliest_departure_at": "最早出发时间",
            "display_name": "成员昵称",
            "travel_mode": "出行方式",
            "participants": "参与成员",
        }
        messages: list[str] = []
        fields: list[str] = []
        log_entries: list[dict[str, str]] = []
        for err in exc.errors():
            loc_parts = [str(p) for p in err.get("loc", ()) if p != "body"]
            raw_field = next(
                (p for p in reversed(loc_parts) if p in field_labels),
                loc_parts[-1] if loc_parts else "参数",
            )
            label = field_labels.get(raw_field, raw_field)
            err_type = str(err.get("type", "invalid"))
            ctx = err.get("ctx") or {}
            if err_type == "greater_than_equal" and "ge" in ctx:
                tip = f"{label}需不小于 {ctx['ge']}"
            elif err_type == "less_than_equal" and "le" in ctx:
                tip = f"{label}需不大于 {ctx['le']}"
            elif "int" in err_type:
                tip = f"{label}请填写整数"
            elif "datetime" in err_type:
                tip = f"{label}格式不正确"
            elif err_type == "string_too_short":
                tip = f"{label}不能为空"
            elif err_type == "missing":
                tip = f"缺少必填项：{label}"
            else:
                tip = f"{label}填写有误"
            if tip not in messages:
                messages.append(tip)
            fields.append(".".join(loc_parts))
            log_entries.append({"loc": ".".join(loc_parts), "type": err_type})

        logger.warning(
            "request_validation_failed",
            extra={"path": request.url.path, "errors": log_entries},
        )
        summary = "；".join(messages[:3]) or "请求参数有误，请检查填写内容"
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": summary,
                    "details": {"fields": fields},
                }
            },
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
