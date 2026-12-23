from datetime import datetime
from typing import Any, Protocol

from pydantic import BaseModel, Field

from app.engine.types import TravelMode
from app.providers.city_hubs import CityHub, Coord


class ExternalRestaurant(BaseModel):
    poi_id: str
    name: str
    address: str = ""
    near_station: str = ""
    coord: Coord
    avg_cost_est: int | None = None
    open_hours_raw: str | None = None
    cuisine: str = ""
    tags: list[str] = Field(default_factory=list)
    business_area: str = ""
    metro_distance_m: int | None = None
    rating: float | None = None
    source: str = "amap"


class RouteResult(BaseModel):
    duration_min: int | None
    walk_distance_m: int | None = None
    transit_cost_yuan: float | None = None
    mode: TravelMode = TravelMode.TRANSIT
    source: str = "amap"
    summary: str = ""


class WeatherForecast(BaseModel):
    adcode: str
    city_name: str = ""
    condition_text: str
    temperature_c: float | None = None
    wind_level: int | None = None
    forecast_date: str
    source: str = "amap"
    fetched_at: datetime


class CacheStore(Protocol):
    async def get(self, namespace: str, key: str) -> dict[str, Any] | None: ...

    async def set(
        self,
        namespace: str,
        key: str,
        payload: dict[str, Any],
        ttl_seconds: int,
        *,
        city: str = "",
        geohash_5: str = "",
    ) -> None: ...


class LocationProvider(Protocol):
    async def search_hubs(self, city: str, query: str) -> list[CityHub]: ...

    async def search_restaurants(
        self,
        city: str,
        center: Coord,
        radius_m: int = 2000,
        keywords: str | None = None,
    ) -> list[ExternalRestaurant]: ...

    async def search_restaurant_by_name(
        self,
        city: str,
        name: str,
    ) -> list[ExternalRestaurant]: ...


class RoutingProvider(Protocol):
    async def estimate_route(
        self,
        origin: Coord,
        dest: Coord,
        city_code: str,
        mode: TravelMode,
        depart_at: datetime,
        *,
        dest_id: str = "",
    ) -> RouteResult: ...


class WeatherProvider(Protocol):
    async def get_forecast(
        self,
        city_adcode: str,
        target_time: datetime,
    ) -> WeatherForecast: ...
