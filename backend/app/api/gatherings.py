import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.collab import extract_participant_token
from app.core.config import Settings
from app.core.db import get_db_session
from app.core.exceptions import NotFoundError, RateLimitExceededError, ValidationDomainError
from app.core.rate_limit import InMemorySlidingWindowRateLimiter
from app.models.restaurant import CandidateRestaurant
from app.schemas.gathering import (
    BatchImportRequest,
    ChatUpdateRequest,
    ConfirmGatheringRequest,
    CreateGatheringRequest,
    ManualRestaurantRequest,
    ParseTextRequest,
    RecomputeRequest,
)
from app.services.analytics_helper import record_event
from app.services.collaboration import find_participant_by_token
from app.services.export import build_calendar_ics
from app.services.gathering import (
    GatheringService,
    ensure_tz,
    load_gathering_by_ref,
    require_host_access,
    verify_host_secret,
)
from app.services.privacy import PrivacyProjector
from app.services.text_import import parse_restaurant_text

DbSession = Annotated[AsyncSession, Depends(get_db_session)]

router = APIRouter(prefix="/api/v1", tags=["gatherings"])


def _host_cookie_name(share_code: str) -> str:
    return f"pgm_host_{share_code}"


def _extract_host_secret(request: Request, share_code: str) -> str | None:
    return request.headers.get("X-Host-Secret") or request.cookies.get(
        _host_cookie_name(share_code)
    )


async def _enforce_rate_limit(request: Request, scope: str, max_requests: int = 30) -> None:
    limiter: InMemorySlidingWindowRateLimiter = request.app.state.rate_limiter
    ip = request.client.host if request.client else "unknown"
    allowed = await limiter.allow(f"{scope}:{ip}", max_requests=max_requests, window_seconds=60.0)
    if not allowed:
        raise RateLimitExceededError()


@router.post("/gatherings")
async def create_gathering(
    req: CreateGatheringRequest,
    request: Request,
    response: Response,
    session: DbSession,
) -> dict[str, Any]:
    await _enforce_rate_limit(request, "create_gathering", max_requests=20)
    svc: GatheringService = request.app.state.gathering_service
    settings: Settings = request.app.state.settings
    gathering, raw_host_secret, _snapshot = await svc.create_gathering(session, req)
    response.set_cookie(
        key=_host_cookie_name(gathering.share_code),
        value=raw_host_secret,
        httponly=True,
        secure=not settings.allow_insecure_cookies,
        samesite="lax",
        max_age=30 * 24 * 3600,
    )
    view = await request.app.state.privacy_projector.build_view(
        session, gathering, viewer_role="host"
    )
    view["host_secret"] = raw_host_secret
    return view


@router.get("/gatherings/{gathering_ref}")
async def get_gathering(
    gathering_ref: str,
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    projector: PrivacyProjector = request.app.state.privacy_projector
    gathering = await load_gathering_by_ref(session, gathering_ref)
    is_host = verify_host_secret(gathering, _extract_host_secret(request, gathering.share_code))
    participant = await find_participant_by_token(
        session, gathering, extract_participant_token(request, gathering.share_code)
    )
    if is_host:
        return await projector.build_view(session, gathering, viewer_role="host")
    if participant is not None:
        return await projector.build_view(
            session, gathering, viewer_role="participant", viewer_participant=participant
        )
    require_host_access(gathering, None)
    return {}


@router.post("/gatherings/{gathering_ref}/chat")
async def chat_update_gathering(
    gathering_ref: str,
    req: ChatUpdateRequest,
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    await _enforce_rate_limit(request, "chat_update", max_requests=30)
    svc: GatheringService = request.app.state.gathering_service
    gathering = await load_gathering_by_ref(session, gathering_ref)
    require_host_access(gathering, _extract_host_secret(request, gathering.share_code))
    outcome = await svc.apply_chat_patch(session, gathering, req.message, req.expected_revision)
    outcome["gathering"] = await request.app.state.privacy_projector.build_view(
        session, gathering, viewer_role="host"
    )
    return outcome


@router.post("/gatherings/{gathering_ref}/recompute")
async def recompute_gathering(
    gathering_ref: str,
    req: RecomputeRequest,
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    await _enforce_rate_limit(request, "recompute", max_requests=40)
    svc: GatheringService = request.app.state.gathering_service
    gathering = await load_gathering_by_ref(session, gathering_ref)
    require_host_access(gathering, _extract_host_secret(request, gathering.share_code))
    await svc.recompute(session, gathering, req)
    return await request.app.state.privacy_projector.build_view(
        session, gathering, viewer_role="host"
    )


@router.post("/gatherings/{gathering_ref}/restaurants")
async def add_or_patch_restaurant(
    gathering_ref: str,
    req: ManualRestaurantRequest,
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    await _enforce_rate_limit(request, "restaurant_patch", max_requests=30)
    svc: GatheringService = request.app.state.gathering_service
    gathering = await load_gathering_by_ref(session, gathering_ref)
    require_host_access(gathering, _extract_host_secret(request, gathering.share_code))
    await svc.add_or_update_restaurant(session, gathering, req)
    return await request.app.state.privacy_projector.build_view(
        session, gathering, viewer_role="host"
    )


@router.post("/gatherings/{gathering_ref}/restaurants/parse-text")
async def parse_restaurants_from_text(
    gathering_ref: str,
    req: ParseTextRequest,
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    await _enforce_rate_limit(request, "restaurant_parse", max_requests=30)
    gathering = await load_gathering_by_ref(session, gathering_ref)
    require_host_access(gathering, _extract_host_secret(request, gathering.share_code))
    candidates, used_llm = await parse_restaurant_text(req.text, request.app.state.llm_client)
    return {
        "candidates": [c.model_dump() for c in candidates],
        "used_llm": used_llm,
        "max_import": 5,
    }


@router.post("/gatherings/{gathering_ref}/restaurants/batch-import")
async def batch_import_restaurants(
    gathering_ref: str,
    req: BatchImportRequest,
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    await _enforce_rate_limit(request, "restaurant_batch_import", max_requests=20)
    svc: GatheringService = request.app.state.gathering_service
    gathering = await load_gathering_by_ref(session, gathering_ref)
    require_host_access(gathering, _extract_host_secret(request, gathering.share_code))
    _snapshot, imported_names = await svc.batch_import_restaurants(session, gathering, req)
    view = await request.app.state.privacy_projector.build_view(
        session, gathering, viewer_role="host"
    )
    view["imported_names"] = imported_names
    return view


@router.post("/gatherings/{gathering_ref}/confirm")
async def confirm_gathering(
    gathering_ref: str,
    req: ConfirmGatheringRequest,
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    svc: GatheringService = request.app.state.gathering_service
    gathering = await load_gathering_by_ref(session, gathering_ref)
    require_host_access(gathering, _extract_host_secret(request, gathering.share_code))
    result = await svc.confirm(session, gathering, req)
    result["gathering"] = await request.app.state.privacy_projector.build_view(
        session, gathering, viewer_role="host"
    )
    return result


@router.post("/gatherings/{gathering_ref}/copy-message")
async def track_group_message_copied(
    gathering_ref: str,
    request: Request,
    session: DbSession,
) -> dict[str, str]:
    gathering = await load_gathering_by_ref(session, gathering_ref)
    await record_event(
        session,
        "group_message_copied",
        is_demo=gathering.is_demo,
        gathering_id=gathering.id,
        host_key=gathering.host_secret_hash[:16],
    )
    await session.commit()
    return {"status": "recorded"}


@router.get("/g/{share_code}/calendar.ics")
async def export_calendar_ics(
    share_code: str,
    session: DbSession,
) -> Response:
    gathering = await load_gathering_by_ref(session, share_code)
    if gathering.status != "confirmed" or gathering.confirmed_restaurant_id is None:
        raise ValidationDomainError("聚会尚未确认，暂时无法导出日历")
    rest = (
        await session.execute(
            select(CandidateRestaurant).where(
                CandidateRestaurant.id == uuid.UUID(str(gathering.confirmed_restaurant_id))
            )
        )
    ).scalar_one_or_none()
    if rest is None:
        raise NotFoundError("未找到已确认的餐厅信息")
    start_time = ensure_tz(gathering.confirmed_time or gathering.target_time)
    ics = build_calendar_ics(
        uid=str(gathering.id),
        title=gathering.title,
        restaurant_name=rest.name,
        address=rest.address,
        start_time=start_time,
        duration_min=gathering.dining_duration_min,
        avg_cost_est=rest.avg_cost_est,
    )
    return Response(
        content=ics.encode("utf-8"),
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="penggemian-{share_code}.ics"'},
    )
