from fastapi import APIRouter, Query, Request

from app.providers.city_hubs import CityHubRegistry
from app.providers.factory import ProviderBundle

router = APIRouter(prefix="/api/v1/cities", tags=["cities"])


@router.get("")
async def list_cities(request: Request) -> dict[str, object]:
    registry: CityHubRegistry = request.app.state.city_hubs
    return {"cities": registry.list_cities()}


@router.get("/{city}/hubs")
async def search_city_hubs(
    city: str,
    request: Request,
    q: str = Query(default="", max_length=64),
    limit: int = Query(default=10, ge=1, le=30),
) -> dict[str, object]:
    registry: CityHubRegistry = request.app.state.city_hubs
    local_results = registry.search_hubs(city, q, limit=limit)
    if local_results or len(q.strip()) < 2:
        return {
            "source": "static_local",
            "hubs": [hub.model_dump() for hub in local_results],
        }
    providers: ProviderBundle = request.app.state.providers
    try:
        remote_results = await providers.location.search_hubs(city, q)
    except Exception:
        return {
            "source": "static_local",
            "hubs": [],
        }
    return {
        "source": providers.mode,
        "hubs": [hub.model_dump() for hub in remote_results[:limit]],
    }
