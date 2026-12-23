from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.collab import extract_host_secret, extract_participant_token
from app.core.db import get_db_session
from app.core.exceptions import ForbiddenError
from app.services.collaboration import find_participant_by_token
from app.services.gathering import load_gathering_by_ref, verify_host_secret
from app.services.weather import WeatherAnalysisService

DbSession = Annotated[AsyncSession, Depends(get_db_session)]

router = APIRouter(prefix="/api/v1", tags=["weather"])


@router.get("/gatherings/{gathering_ref}/weather-analysis")
async def get_weather_analysis(
    gathering_ref: str,
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    gathering = await load_gathering_by_ref(session, gathering_ref)
    is_host = verify_host_secret(gathering, extract_host_secret(request, gathering.share_code))
    participant = await find_participant_by_token(
        session, gathering, extract_participant_token(request, gathering.share_code)
    )
    if not is_host and participant is None:
        raise ForbiddenError("需要发起人或参与者凭证才能查看天气分析")
    svc: WeatherAnalysisService = request.app.state.weather_service
    return await svc.analyze(session, gathering)
