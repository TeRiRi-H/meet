import asyncio
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from app.core.exceptions import ExternalProviderError
from app.core.logging import get_logger
from app.engine.types import TravelMode
from app.providers.base import ExternalRestaurant, RouteResult, WeatherForecast
from app.providers.cache import (
    POI_CACHE_TTL_SECONDS,
    ROUTE_CACHE_TTL_SECONDS,
    WEATHER_CACHE_TTL_SECONDS,
    LayeredCacheStore,
    grid_bucket,
    poi_cache_key,
    route_cache_key,
    weather_cache_key,
)
from app.providers.city_hubs import CityHub, Coord
from app.providers.limiter import AsyncTokenBucket, QuotaTracker, SingleflightGroup
from app.providers.mock import haversine_km

logger = get_logger(__name__)

AMAP_BASE_URL = "https://restapi.amap.com"
_QPS_ERROR_CODES = {"10021", "CUQPS_HAS_EXCEEDED_THE_LIMIT"}
_QUOTA_ERROR_CODES = {"10003", "DAILY_QUERY_OVER_LIMIT", "INVALID_USER_KEY"}

# Inverse-speed weights pull the candidate area toward slower commuters.
TRAVEL_SPEED_KMH: dict[TravelMode, float] = {
    TravelMode.WALKING: 5.0,
    TravelMode.BICYCLING: 15.0,
    TravelMode.TRANSIT: 25.0,
    TravelMode.DRIVING: 40.0,
}


@dataclass(frozen=True)
class WeightedOrigin:
    coord: Coord
    mode: TravelMode = TravelMode.TRANSIT


def _offset_coord(base: Coord, dx_km: float, dy_km: float) -> Coord:
    lat_rad = math.radians(base.lat)
    km_per_deg_lat = 111.0
    km_per_deg_lng = max(10.0, 111.0 * math.cos(lat_rad))
    return Coord(
        lng=max(-180.0, min(180.0, base.lng + dx_km / km_per_deg_lng)),
        lat=max(-90.0, min(90.0, base.lat + dy_km / km_per_deg_lat)),
    )


def select_search_centers(
    member_coords: list[Coord],
    hot_hubs: list[CityHub],
    max_centers: int = 3,
    *,
    weighted_origins: list[WeightedOrigin] | None = None,
    all_hubs: list[CityHub] | None = None,
) -> list[Coord]:
    """Inverse-speed weighted centroid + zero-API local subway hub snapping & deduplication."""
    if weighted_origins:
        total_weight = 0.0
        sum_lng = 0.0
        sum_lat = 0.0
        coords_for_spread: list[Coord] = []
        for item in weighted_origins:
            speed = TRAVEL_SPEED_KMH.get(item.mode, 25.0)
            weight = 1.0 / speed
            sum_lng += item.coord.lng * weight
            sum_lat += item.coord.lat * weight
            total_weight += weight
            coords_for_spread.append(item.coord)
        centroid = Coord(
            lng=round(sum_lng / total_weight, 5),
            lat=round(sum_lat / total_weight, 5),
        )
    elif member_coords:
        avg_lng = sum(c.lng for c in member_coords) / len(member_coords)
        avg_lat = sum(c.lat for c in member_coords) / len(member_coords)
        centroid = Coord(lng=round(avg_lng, 5), lat=round(avg_lat, 5))
        coords_for_spread = member_coords
    else:
        return [hub.coord for hub in hot_hubs[:max_centers]]

    pool = all_hubs if all_hubs else hot_hubs
    if not pool:
        return [centroid]

    # Sample up to 5 local points around centroid and snap to nearest subway hub (0 API calls).
    sample_points = [centroid]
    if len(coords_for_spread) >= 2 and max_centers > 1:
        max_dist_km = 0.0
        for i, a in enumerate(coords_for_spread):
            for b in coords_for_spread[i + 1 :]:
                max_dist_km = max(max_dist_km, haversine_km(a, b))
        if max_dist_km > 2.0:
            step_km = min(max_dist_km * 0.3, 2.5)
            sample_points.extend(
                [
                    _offset_coord(centroid, step_km, 0.0),
                    _offset_coord(centroid, -step_km, 0.0),
                    _offset_coord(centroid, 0.0, step_km),
                    _offset_coord(centroid, 0.0, -step_km),
                ]
            )

    snapped_hubs: dict[str, CityHub] = {}
    for pt in sample_points:
        nearest = min(
            pool,
            key=lambda hub: (
                haversine_km(pt, hub.coord) - (0.3 if hub.is_hot_area else 0.0),
                hub.id,
            ),
            default=None,
        )
        if nearest is not None and haversine_km(pt, nearest.coord) <= 2.5:
            snapped_hubs[nearest.id] = nearest

    if snapped_hubs:
        ordered_hubs = sorted(
            snapped_hubs.values(),
            key=lambda hub: haversine_km(centroid, hub.coord),
        )
        centers: list[Coord] = []
        for hub in ordered_hubs:
            if all(haversine_km(hub.coord, existing) >= 1.2 for existing in centers):
                centers.append(hub.coord)
            if len(centers) >= max_centers:
                break
        if len(centers) < max_centers:
            for hub in sorted(hot_hubs, key=lambda h: haversine_km(centroid, h.coord)):
                if all(haversine_km(hub.coord, existing) >= 1.2 for existing in centers):
                    centers.append(hub.coord)
                if len(centers) >= max_centers:
                    break
        return centers

    # Fallback when no local subway station is within 2.5 km of sampled points.
    centers = [centroid]
    if hot_hubs and max_centers > 1:
        sorted_hubs = sorted(hot_hubs, key=lambda hub: haversine_km(centroid, hub.coord))
        for hub in sorted_hubs:
            if all(haversine_km(hub.coord, existing) >= 1.2 for existing in centers):
                centers.append(hub.coord)
            if len(centers) >= max_centers:
                break
    return centers


def _parse_coord(raw: str | None) -> Coord | None:
    if not raw or "," not in raw:
        return None
    parts = raw.split(",", 1)
    try:
        lng, lat = float(parts[0].strip()), float(parts[1].strip())
    except ValueError:
        return None
    if not (-180.0 <= lng <= 180.0 and -90.0 <= lat <= 90.0):
        return None
    return Coord(lng=lng, lat=lat)


def _parse_optional_int_cost(raw: Any) -> int | None:
    if raw is None or isinstance(raw, list):
        return None
    text = str(raw).strip()
    if not text:
        return None
    try:
        val = float(text)
    except ValueError:
        return None
    if val <= 0:
        return None
    return round(val)


def _parse_optional_float(raw: Any) -> float | None:
    if raw is None or isinstance(raw, list):
        return None
    try:
        val = float(str(raw).strip())
    except ValueError:
        return None
    return val if val >= 0 else None


def _parse_wind_level(raw: Any) -> int | None:
    if raw is None:
        return None
    text = str(raw).strip().lstrip("≤<>")
    for token in text.replace("级", "").split("-"):
        token = token.strip()
        if token.isdigit():
            return int(token)
    return None


def _parse_poi(raw: dict[str, Any]) -> ExternalRestaurant | None:
    coord = _parse_coord(raw.get("location"))
    poi_id = str(raw.get("id") or "").strip()
    name = str(raw.get("name") or "").strip()
    if not coord or not poi_id or not name:
        return None
    business = raw.get("business") if isinstance(raw.get("business"), dict) else {}
    open_hours = (
        str(business.get("opentime_week") or "").strip()
        or str(business.get("opentime_today") or "").strip()
        or None
    )
    tag_raw = str(business.get("tag") or "").strip()
    tags = [t.strip() for t in tag_raw.replace(";", ",").split(",") if t.strip()]
    type_raw = str(raw.get("type") or "")
    cuisine = type_raw.split(";")[-1].strip() if type_raw else (tags[0] if tags else "")
    business_area = str(business.get("business_area") or "").strip()
    return ExternalRestaurant(
        poi_id=poi_id,
        name=name,
        address=str(raw.get("address") or ""),
        near_station=business_area,
        coord=coord,
        avg_cost_est=_parse_optional_int_cost(business.get("cost")),
        open_hours_raw=open_hours,
        cuisine=cuisine,
        tags=tags,
        business_area=business_area,
        metro_distance_m=None,
        rating=_parse_optional_float(business.get("rating")),
        source="amap",
    )


_CITY_REGION_MAP = {
    "beijing": "010",
    "北京": "010",
    "北京市": "010",
    "shanghai": "021",
    "上海": "021",
    "上海市": "021",
}


def _normalize_region(city: str) -> str:
    clean = city.strip().lower()
    return _CITY_REGION_MAP.get(clean, city.strip())


class AmapProvider:
    """Single primary map provider wrapping AMap v5 (POI/direction) and v3 (weather)."""

    def __init__(
        self,
        api_key: str,
        *,
        cache: LayeredCacheStore | None = None,
        limiter: AsyncTokenBucket | None = None,
        singleflight: SingleflightGroup | None = None,
        quota: QuotaTracker | None = None,
        client: httpx.AsyncClient | None = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        self._api_key = api_key
        self._cache = cache or LayeredCacheStore()
        self._limiter = limiter or AsyncTokenBucket(rate_per_sec=2.5, capacity=2.5)
        self._singleflight = singleflight or SingleflightGroup()
        self.quota = quota or QuotaTracker()
        self._client = client
        self._timeout = timeout_seconds

    async def _request_json(
        self,
        path: str,
        params: dict[str, Any],
        quota_kind: str,
    ) -> dict[str, Any]:
        if self.quota.is_circuit_open(quota_kind):
            raise ExternalProviderError(
                message="地图服务额度已达保护阈值，已切换为仅使用缓存与手动模式",
                details={"provider": "amap", "kind": quota_kind, "reason": "quota_circuit_open"},
            )
        await self._limiter.acquire()
        full_params = {**params, "key": self._api_key}
        url = f"{AMAP_BASE_URL}{path}"
        try:
            if self._client is not None:
                resp = await self._client.get(url, params=full_params, timeout=self._timeout)
            else:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    resp = await client.get(url, params=full_params)
            resp.raise_for_status()
            data = resp.json()
        except httpx.TimeoutException as err:
            raise ExternalProviderError(
                message="高德地图请求超时，请稍后重试",
                details={"provider": "amap", "path": path},
            ) from err
        except (httpx.HTTPError, ValueError) as err:
            raise ExternalProviderError(
                message="高德地图响应异常",
                details={"provider": "amap", "path": path},
            ) from err

        self.quota.record_call(quota_kind)
        if self.quota.is_warning(quota_kind):
            logger.warning("amap_quota_warning", extra={"kind": quota_kind})

        status = str(data.get("status", "0"))
        infocode = str(data.get("infocode", ""))
        info = str(data.get("info", ""))
        if status != "1":
            if infocode in _QPS_ERROR_CODES or info in _QPS_ERROR_CODES:
                msg = "高德接口并发受限，请稍后重试"
            elif infocode in _QUOTA_ERROR_CODES or info in _QUOTA_ERROR_CODES:
                msg = "高德接口配额超限或密钥无效"
            else:
                msg = f"高德接口返回错误: {info or infocode}"
            raise ExternalProviderError(
                message=msg,
                details={"provider": "amap", "infocode": infocode, "info": info},
            )
        return data

    async def search_hubs(self, city: str, query: str) -> list[CityHub]:
        if not query.strip():
            return []
        key = f"poi:hub:{city.lower()}:{query.strip().lower()}"
        cached = await self._cache.get("poi", key)
        if cached is not None:
            self.quota.record_cache_hit()
            return [CityHub.model_validate(item) for item in cached.get("items", [])]

        if self.quota.is_circuit_open("poi"):
            return []

        async def fetch() -> dict[str, Any]:
            data = await self._request_json(
                "/v5/place/text",
                {
                    "keywords": query,
                    "region": _normalize_region(city),
                    "city_limit": "true",
                    "page_size": 10,
                },
                "poi",
            )
            hubs: list[dict[str, Any]] = []
            for raw in data.get("pois") or []:
                coord = _parse_coord(raw.get("location"))
                if not coord:
                    continue
                hubs.append(
                    CityHub(
                        id=f"amap_{raw.get('id', '')}",
                        name=str(raw.get("name") or ""),
                        lng=coord.lng,
                        lat=coord.lat,
                        business_area=str(raw.get("adname") or ""),
                        city=city,
                        city_code=str(raw.get("citycode") or ""),
                        adcode=str(raw.get("adcode") or ""),
                    ).model_dump()
                )
            payload = {"items": hubs}
            await self._cache.set("poi", key, payload, POI_CACHE_TTL_SECONDS, city=city)
            return payload

        result = await self._singleflight.do(key, fetch)
        return [CityHub.model_validate(item) for item in result.get("items", [])]

    async def search_restaurants(
        self,
        city: str,
        center: Coord,
        radius_m: int = 2000,
        keywords: str | None = None,
    ) -> list[ExternalRestaurant]:
        key = poi_cache_key(city, center.lng, center.lat, keywords)
        cached = await self._cache.get("poi", key)
        if cached is not None:
            self.quota.record_cache_hit()
            return [ExternalRestaurant.model_validate(item) for item in cached.get("items", [])]

        if self.quota.is_circuit_open("poi"):
            return []

        async def fetch() -> dict[str, Any]:
            params: dict[str, Any] = {
                "location": f"{center.lng:.6f},{center.lat:.6f}",
                "radius": radius_m,
                "types": "050000",
                "page_size": 15,
                "show_fields": "business",
            }
            if keywords and keywords.strip():
                params["keywords"] = keywords.strip()
            data = await self._request_json("/v5/place/around", params, "poi")
            items = [
                parsed.model_dump()
                for raw in (data.get("pois") or [])
                if (parsed := _parse_poi(raw)) is not None
            ]
            payload = {"items": items}
            await self._cache.set(
                "poi",
                key,
                payload,
                POI_CACHE_TTL_SECONDS,
                city=city,
                geohash_5=grid_bucket(center.lng, center.lat, 2),
            )
            return payload

        result = await self._singleflight.do(key, fetch)
        return [ExternalRestaurant.model_validate(item) for item in result.get("items", [])]

    async def search_restaurant_by_name(
        self,
        city: str,
        name: str,
    ) -> list[ExternalRestaurant]:
        clean = name.strip()
        if not clean:
            return []
        key = f"poi:name:{city.lower()}:{clean.lower()}"
        cached = await self._cache.get("poi", key)
        if cached is not None:
            self.quota.record_cache_hit()
            return [ExternalRestaurant.model_validate(item) for item in cached.get("items", [])]

        if self.quota.is_circuit_open("poi"):
            return []

        async def fetch() -> dict[str, Any]:
            data = await self._request_json(
                "/v5/place/text",
                {
                    "keywords": clean,
                    "region": _normalize_region(city),
                    "city_limit": "true",
                    "types": "050000",
                    "page_size": 5,
                    "show_fields": "business",
                },
                "poi",
            )
            items = [
                parsed.model_dump()
                for raw in (data.get("pois") or [])
                if (parsed := _parse_poi(raw)) is not None
            ]
            payload = {"items": items}
            await self._cache.set("poi", key, payload, POI_CACHE_TTL_SECONDS, city=city)
            return payload

        result = await self._singleflight.do(key, fetch)
        return [ExternalRestaurant.model_validate(item) for item in result.get("items", [])]

    async def estimate_route(
        self,
        origin: Coord,
        dest: Coord,
        city_code: str,
        mode: TravelMode,
        depart_at: datetime,
        *,
        dest_id: str = "",
    ) -> RouteResult:
        target_id = dest_id or grid_bucket(dest.lng, dest.lat, 4)
        key = route_cache_key(origin.lng, origin.lat, target_id, mode, depart_at)
        cached = await self._cache.get("route", key)
        if cached is not None and cached.get("duration_min") is not None:
            self.quota.record_cache_hit()
            return RouteResult.model_validate(cached)

        dist_km = haversine_km(origin, dest)

        async def fetch() -> dict[str, Any]:
            origin_str = f"{origin.lng:.6f},{origin.lat:.6f}"
            dest_str = f"{dest.lng:.6f},{dest.lat:.6f}"
            parsed = await self._fetch_route_by_mode(
                origin_str, dest_str, city_code, mode, depart_at, dist_km=dist_km
            )
            payload = parsed.model_dump()
            if parsed.duration_min is not None:
                await self._cache.set("route", key, payload, ROUTE_CACHE_TTL_SECONDS)
            return payload

        result = await self._singleflight.do(key, fetch)
        return RouteResult.model_validate(result)

    async def _fetch_walking_route(
        self,
        origin: str,
        dest: str,
        result_mode: TravelMode,
        dist_km: float,
    ) -> RouteResult:
        if dist_km <= 0.05:
            return RouteResult(
                duration_min=1,
                walk_distance_m=max(10, int(dist_km * 1000)),
                mode=result_mode,
                source="amap",
                summary="步行直达",
            )
        data = await self._request_json(
            "/v5/direction/walking",
            {"origin": origin, "destination": dest, "show_fields": "cost"},
            "route",
        )
        paths = (data.get("route") or {}).get("paths") or []
        if not paths:
            if dist_km <= 0.5:
                return RouteResult(
                    duration_min=max(1, math.ceil(dist_km / 0.075)),
                    walk_distance_m=max(10, int(dist_km * 1000)),
                    mode=result_mode,
                    source="amap",
                    summary="步行直达",
                )
            return RouteResult(duration_min=None, mode=result_mode, source="amap")
        best = paths[0]
        cost = best.get("cost") if isinstance(best.get("cost"), dict) else {}
        dur_raw = cost.get("duration") or best.get("duration")
        duration_min = (
            max(1, math.ceil(int(float(dur_raw)) / 60))
            if dur_raw is not None and str(dur_raw).strip() != ""
            else None
        )
        dist_m = int(float(best["distance"])) if best.get("distance") else None
        return RouteResult(
            duration_min=duration_min,
            walk_distance_m=dist_m,
            transit_cost_yuan=0.0 if result_mode == TravelMode.TRANSIT else None,
            mode=result_mode,
            source="amap",
            summary="步行直达",
        )

    async def _fetch_route_by_mode(
        self,
        origin: str,
        dest: str,
        city_code: str,
        mode: TravelMode,
        depart_at: datetime,
        *,
        dist_km: float = 999.0,
    ) -> RouteResult:
        if mode == TravelMode.WALKING:
            return await self._fetch_walking_route(origin, dest, TravelMode.WALKING, dist_km)

        if mode == TravelMode.TRANSIT:
            if dist_km <= 0.8:
                return await self._fetch_walking_route(origin, dest, TravelMode.TRANSIT, dist_km)
            data = await self._request_json(
                "/v5/direction/transit/integrated",
                {
                    "origin": origin,
                    "destination": dest,
                    "city1": city_code,
                    "city2": city_code,
                    "strategy": 0,
                    "date": depart_at.strftime("%Y-%m-%d"),
                    "time": depart_at.strftime("%H-%M"),
                    "show_fields": "cost",
                },
                "route",
            )
            transits = (data.get("route") or {}).get("transits") or []
            if not transits:
                if dist_km <= 3.0:
                    return await self._fetch_walking_route(
                        origin, dest, TravelMode.TRANSIT, dist_km
                    )
                return RouteResult(duration_min=None, mode=mode, source="amap")
            best = transits[0]
            cost = best.get("cost") if isinstance(best.get("cost"), dict) else {}
            dur_raw = cost.get("duration") or best.get("duration")
            duration_min = (
                max(1, math.ceil(int(float(dur_raw)) / 60))
                if dur_raw is not None and str(dur_raw).strip() != ""
                else None
            )
            walk_m = int(float(best["walking_distance"])) if best.get("walking_distance") else None
            fare = _parse_optional_float(cost.get("transit_fee"))
            return RouteResult(
                duration_min=duration_min,
                walk_distance_m=walk_m,
                transit_cost_yuan=fare,
                mode=mode,
                source="amap",
            )

        path_map = {
            TravelMode.DRIVING: "/v5/direction/driving",
            TravelMode.BICYCLING: "/v5/direction/bicycling",
        }
        data = await self._request_json(
            path_map[mode],
            {"origin": origin, "destination": dest, "show_fields": "cost"},
            "route",
        )
        paths = (data.get("route") or {}).get("paths") or []
        if not paths:
            return RouteResult(duration_min=None, mode=mode, source="amap")
        best = paths[0]
        cost = best.get("cost") if isinstance(best.get("cost"), dict) else {}
        dur_raw = cost.get("duration") or best.get("duration")
        duration_min = (
            max(1, math.ceil(int(float(dur_raw)) / 60))
            if dur_raw is not None and str(dur_raw).strip() != ""
            else None
        )
        fare = _parse_optional_float(cost.get("taxi_cost")) if mode == TravelMode.DRIVING else None
        return RouteResult(
            duration_min=duration_min,
            walk_distance_m=None,
            transit_cost_yuan=fare,
            mode=mode,
            source="amap",
        )

    async def estimate_route_matrix(
        self,
        origins: list[tuple[str, Coord, TravelMode, datetime]],
        restaurants: list[ExternalRestaurant],
        city_code: str,
        *,
        max_candidates: int = 8,
    ) -> dict[tuple[str, str], RouteResult]:
        selected = restaurants[:max_candidates]
        semaphore = asyncio.Semaphore(4)
        output: dict[tuple[str, str], RouteResult] = {}

        async def run_one(
            member_id: str,
            origin: Coord,
            mode: TravelMode,
            depart_at: datetime,
            rest: ExternalRestaurant,
        ) -> None:
            async with semaphore:
                res = await self.estimate_route(
                    origin, rest.coord, city_code, mode, depart_at, dest_id=rest.poi_id
                )
                output[(rest.poi_id, member_id)] = res

        tasks = [
            run_one(member_id, origin, mode, depart_at, rest)
            for rest in selected
            for member_id, origin, mode, depart_at in origins
        ]
        await asyncio.gather(*tasks)
        return output

    async def get_forecast(self, city_adcode: str, target_time: datetime) -> WeatherForecast:
        target_date = target_time.strftime("%Y-%m-%d")
        key = weather_cache_key(city_adcode, target_date)
        cached = await self._cache.get("weather", key)
        if cached is not None:
            self.quota.record_cache_hit()
            return WeatherForecast.model_validate(cached)

        async def fetch() -> dict[str, Any]:
            data = await self._request_json(
                "/v3/weather/weatherInfo",
                {"city": city_adcode, "extensions": "all"},
                "weather",
            )
            forecasts = data.get("forecasts") or []
            if not forecasts:
                raise ExternalProviderError(message="未获取到目标城市天气预报")
            block = forecasts[0]
            casts = block.get("casts") or []
            chosen = next(
                (c for c in casts if c.get("date") == target_date), casts[0] if casts else {}
            )
            is_evening = target_time.hour >= 17
            condition = str(
                chosen.get("nightweather" if is_evening else "dayweather")
                or chosen.get("dayweather")
                or "未知"
            )
            temp_raw = chosen.get("nighttemp" if is_evening else "daytemp")
            wind_raw = chosen.get("nightpower" if is_evening else "daypower")
            parsed = WeatherForecast(
                adcode=city_adcode,
                city_name=str(block.get("city") or city_adcode),
                condition_text=condition,
                temperature_c=_parse_optional_float(temp_raw),
                wind_level=_parse_wind_level(wind_raw),
                forecast_date=str(chosen.get("date") or target_date),
                source="amap",
                fetched_at=datetime.now(UTC),
            )
            payload = parsed.model_dump(mode="json")
            await self._cache.set("weather", key, payload, WEATHER_CACHE_TTL_SECONDS)
            return payload

        result = await self._singleflight.do(key, fetch)
        return WeatherForecast.model_validate(result)
