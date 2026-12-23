from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.db import get_db_session
from app.core.exceptions import UnauthorizedError
from app.core.security import constant_time_equals
from app.services.metrics import compute_metrics

DbSession = Annotated[AsyncSession, Depends(get_db_session)]

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


def _extract_admin_token(request: Request) -> str:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.headers.get("X-Admin-Token", "").strip()


@router.get("/metrics")
async def get_admin_metrics(
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    settings: Settings = request.app.state.settings
    provided = _extract_admin_token(request)
    if not provided or not constant_time_equals(provided, settings.admin_token):
        raise UnauthorizedError("管理员口令无效")
    return await compute_metrics(session, request.app.state.providers)
