from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.logging import get_logger
from app.providers.amap import AmapProvider
from app.providers.base import LocationProvider, RoutingProvider, WeatherProvider
from app.providers.cache import LayeredCacheStore
from app.providers.city_hubs import CityHubRegistry
from app.providers.limiter import QuotaTracker
from app.providers.mock import DemoMockProvider

logger = get_logger(__name__)


@dataclass
class ProviderBundle:
    mode: str
    location: LocationProvider
    routing: RoutingProvider
    weather: WeatherProvider
    quota: QuotaTracker
    cache: LayeredCacheStore


def build_providers(
    settings: Settings,
    city_hubs: CityHubRegistry,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> ProviderBundle:
    cache = LayeredCacheStore(session_factory=session_factory)
    quota = QuotaTracker()
    if settings.map_provider_mode == "amap":
        if settings.amap_api_key:
            amap = AmapProvider(settings.amap_api_key, cache=cache, quota=quota)
            return ProviderBundle(
                mode="amap",
                location=amap,
                routing=amap,
                weather=amap,
                quota=quota,
                cache=cache,
            )
        logger.warning("amap_key_missing_fallback_to_mock")

    mock = DemoMockProvider(city_hubs=city_hubs)
    return ProviderBundle(
        mode="mock",
        location=mock,
        routing=mock,
        weather=mock,
        quota=quota,
        cache=cache,
    )
