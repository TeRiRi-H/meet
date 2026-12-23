import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.db import get_db_session
from app.core.event_bus import EventBus
from app.core.exceptions import ForbiddenError, RateLimitExceededError
from app.core.rate_limit import InMemorySlidingWindowRateLimiter
from app.schemas.views import (
    InviteToggleRequest,
    JoinParticipantRequest,
    UpdateMeRequest,
    VoteRequest,
)
from app.services.analytics_helper import record_event
from app.services.collaboration import (
    CollaborationService,
    find_participant_by_token,
    verify_invite_token,
)
from app.services.gathering import load_gathering_by_ref, require_host_access, verify_host_secret
from app.services.privacy import PrivacyProjector

DbSession = Annotated[AsyncSession, Depends(get_db_session)]

router = APIRouter(prefix="/api/v1", tags=["collaboration"])


def part_cookie_name(share_code: str) -> str:
    return f"pgm_part_{share_code}"


def extract_host_secret(request: Request, share_code: str) -> str | None:
    return request.headers.get("X-Host-Secret") or request.cookies.get(f"pgm_host_{share_code}")


def extract_participant_token(request: Request, share_code: str) -> str | None:
    return request.headers.get("X-Participant-Token") or request.cookies.get(
        part_cookie_name(share_code)
    )


async def _limit(request: Request, scope: str, max_requests: int = 30) -> None:
    limiter: InMemorySlidingWindowRateLimiter = request.app.state.rate_limiter
    ip = request.client.host if request.client else "unknown"
    if not await limiter.allow(f"{scope}:{ip}", max_requests=max_requests, window_seconds=60.0):
        raise RateLimitExceededError()


@router.post("/gatherings/{gathering_ref}/invite/toggle")
async def toggle_invite(
    gathering_ref: str,
    req: InviteToggleRequest,
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    gathering = await load_gathering_by_ref(session, gathering_ref)
    require_host_access(gathering, extract_host_secret(request, gathering.share_code))
    collab: CollaborationService = request.app.state.collaboration_service
    return await collab.toggle_invite(session, gathering, req)


@router.get("/g/{share_code}/public")
async def get_public_summary(
    share_code: str,
    request: Request,
    session: DbSession,
    t: str | None = Query(default=None),
) -> dict[str, Any]:
    gathering = await load_gathering_by_ref(session, share_code)
    is_host = verify_host_secret(gathering, extract_host_secret(request, share_code))
    part = await find_participant_by_token(
        session, gathering, extract_participant_token(request, share_code)
    )
    invite_ok = verify_invite_token(gathering, t)
    if not (is_host or part is not None or invite_ok or gathering.status == "confirmed"):
        raise ForbiddenError("邀请链接已关闭或已失效")

    if invite_ok:
        await record_event(
            session,
            "invite_opened",
            is_demo=gathering.is_demo,
            gathering_id=gathering.id,
        )
        await session.commit()

    projector: PrivacyProjector = request.app.state.privacy_projector
    summary = await projector.build_public_summary(session, gathering)
    return summary.model_dump(mode="json")


@router.post("/g/{share_code}/participants")
async def join_gathering(
    share_code: str,
    req: JoinParticipantRequest,
    request: Request,
    response: Response,
    session: DbSession,
) -> dict[str, Any]:
    await _limit(request, "join_participant", max_requests=25)
    gathering = await load_gathering_by_ref(session, share_code)
    collab: CollaborationService = request.app.state.collaboration_service
    settings: Settings = request.app.state.settings
    _participant, raw_token, view = await collab.join_participant(session, gathering, req)
    response.set_cookie(
        key=part_cookie_name(share_code),
        value=raw_token,
        httponly=True,
        secure=not settings.allow_insecure_cookies,
        samesite="lax",
        max_age=30 * 24 * 3600,
    )
    view["participant_token"] = raw_token
    return view


@router.patch("/g/{share_code}/me")
async def update_my_profile(
    share_code: str,
    req: UpdateMeRequest,
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    gathering = await load_gathering_by_ref(session, share_code)
    participant = await find_participant_by_token(
        session, gathering, extract_participant_token(request, share_code)
    )
    if participant is None:
        raise ForbiddenError("需要本人参与者凭证才能修改资料")
    collab: CollaborationService = request.app.state.collaboration_service
    return await collab.update_me(session, gathering, participant, req)


@router.delete("/g/{share_code}/me")
async def delete_my_profile(
    share_code: str,
    request: Request,
    response: Response,
    session: DbSession,
    reason: str | None = Query(default=None, max_length=200),
) -> dict[str, Any]:
    gathering = await load_gathering_by_ref(session, share_code)
    participant = await find_participant_by_token(
        session, gathering, extract_participant_token(request, share_code)
    )
    if participant is None:
        raise ForbiddenError("需要本人参与者凭证才能撤回资料")
    collab: CollaborationService = request.app.state.collaboration_service
    result = await collab.delete_me(session, gathering, participant, reason=reason)
    response.delete_cookie(key=part_cookie_name(share_code))
    return result


@router.post("/g/{share_code}/votes")
async def cast_vote(
    share_code: str,
    req: VoteRequest,
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    gathering = await load_gathering_by_ref(session, share_code)
    is_host = verify_host_secret(gathering, extract_host_secret(request, share_code))
    participant = await find_participant_by_token(
        session, gathering, extract_participant_token(request, share_code)
    )
    if not is_host and participant is None:
        raise ForbiddenError("请先加入该聚会后再表态")
    collab: CollaborationService = request.app.state.collaboration_service
    return await collab.cast_vote(
        session, gathering, participant=participant, is_host=is_host, req=req
    )


@router.get("/gatherings/{gathering_ref}/events")
async def stream_gathering_events(
    gathering_ref: str,
    request: Request,
    session: DbSession,
) -> StreamingResponse:
    gathering = await load_gathering_by_ref(session, gathering_ref)
    is_host = verify_host_secret(gathering, extract_host_secret(request, gathering.share_code))
    participant = await find_participant_by_token(
        session, gathering, extract_participant_token(request, gathering.share_code)
    )
    if not is_host and participant is None:
        raise ForbiddenError("需要发起人或参与者凭证才能订阅实时动态")

    event_bus: EventBus = request.app.state.event_bus
    topic = str(gathering.id)

    async def event_generator() -> AsyncIterator[str]:
        initial = json.dumps({"revision": gathering.revision}, ensure_ascii=False)
        yield f"event: connected\ndata: {initial}\n\n"
        async with event_bus.subscribe(topic) as queue:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                    data = json.dumps(event.payload, ensure_ascii=False)
                    yield f"event: {event.event_type}\ndata: {data}\n\n"
                except TimeoutError:
                    yield ": keepalive\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
