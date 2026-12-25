from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.db import get_db_session
from app.core.exceptions import RateLimitExceededError
from app.core.rate_limit import InMemorySlidingWindowRateLimiter
from app.services.memory import MemoryService, RecoverMemoryRequest, UpdateMemoryRequest

DbSession = Annotated[AsyncSession, Depends(get_db_session)]

router = APIRouter(prefix="/api/v1/memory", tags=["memory"])
MEMORY_COOKIE = "pgm_memory"


def _extract_memory_token(request: Request) -> str | None:
    return request.headers.get("X-Memory-Token") or request.cookies.get(MEMORY_COOKIE)


@router.get("/profile")
async def get_memory_profile(
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    svc: MemoryService = request.app.state.memory_service
    return await svc.get_profile(session, _extract_memory_token(request))


@router.put("/profile")
async def upsert_memory_profile(
    req: UpdateMemoryRequest,
    request: Request,
    response: Response,
    session: DbSession,
) -> dict[str, Any]:
    svc: MemoryService = request.app.state.memory_service
    settings: Settings = request.app.state.settings
    token, payload = await svc.upsert_profile(session, _extract_memory_token(request), req)
    if token is None:
        response.delete_cookie(key=MEMORY_COOKIE)
    else:
        response.set_cookie(
            key=MEMORY_COOKIE,
            value=token,
            httponly=True,
            secure=not settings.allow_insecure_cookies,
            samesite="lax",
            max_age=180 * 24 * 3600,
        )
        payload["memory_token"] = token
    return payload


@router.post("/recover")
async def recover_memory_profile(
    req: RecoverMemoryRequest,
    request: Request,
    response: Response,
    session: DbSession,
) -> dict[str, Any]:
    limiter: InMemorySlidingWindowRateLimiter = request.app.state.rate_limiter
    ip = request.client.host if request.client else "unknown"
    if not await limiter.allow(f"memory_recover:{ip}", max_requests=5, window_seconds=60.0):
        raise RateLimitExceededError("恢复尝试过于频繁，请稍后再试")
    svc: MemoryService = request.app.state.memory_service
    settings: Settings = request.app.state.settings
    rotated, payload = await svc.recover(session, req.recovery_code)
    response.set_cookie(
        key=MEMORY_COOKIE,
        value=rotated,
        httponly=True,
        secure=not settings.allow_insecure_cookies,
        samesite="lax",
        max_age=180 * 24 * 3600,
    )
    payload["memory_token"] = rotated
    return payload


@router.post("/confirm")
async def confirm_memory_profile(
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    svc: MemoryService = request.app.state.memory_service
    return await svc.confirm_profile(session, _extract_memory_token(request))


@router.delete("/profile")
async def delete_memory_profile(
    request: Request,
    response: Response,
    session: DbSession,
) -> dict[str, object]:
    svc: MemoryService = request.app.state.memory_service
    deleted = await svc.delete_profile(session, _extract_memory_token(request))
    response.delete_cookie(key=MEMORY_COOKIE)
    return {"deleted": deleted}
