import hashlib
import math
from datetime import UTC, datetime

from app.engine.types import TravelMode
from app.providers.base import ExternalRestaurant, RouteResult, WeatherForecast
from app.providers.city_hubs import CityHub, CityHubRegistry, Coord


def haversine_km(a: Coord, b: Coord) -> float:
    radius = 6371.0
    lat1, lat2 = math.radians(a.lat), math.radians(b.lat)
    dlat = math.radians(b.lat - a.lat)
    dlng = math.radians(b.lng - a.lng)
    hav = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(min(1.0, hav)))


_MOCK_TEMPLATES = (
    ("巷里小馆", "家常菜", 92, "11:00-22:00", 220, 4.6),
    ("青禾砂锅", "家常菜", 72, "11:00-21:30", 160, 4.5),
    ("松风小厨", "融合菜", 96, "11:00-22:00", 260, 4.7),
    ("老地方", "家常菜", 76, "10:30-21:30", 380, 4.4),
    ("街角云吞", "小吃快餐", None, None, 420, 4.1),
    ("山茶小院", "江浙菜", 108, "11:30-22:00", 190, 4.8),
    ("沸点老火锅", "火锅", 118, "11:00-23:30", 240, 4.7),
    ("蜀风江湖菜", "川菜", 86, "11:00-22:30", 310, 4.5),
    ("禾木日料", "日料", 136, "11:30-22:00", 210, 4.7),
    ("炙火烤肉", "烧烤烤肉", 112, "11:30-23:00", 290, 4.6),
    ("岭南茶餐厅", "粤菜", 88, "10:30-22:00", 170, 4.6),
)


class DemoMockProvider:
    """Zero-network deterministic provider used for mock mode and automated testing."""

    def __init__(
        self,
        city_hubs: CityHubRegistry | None = None,
        *,
        mock_weather_condition: str = "多云",
        mock_weather_temp_c: float = 18.0,
        mock_weather_wind_level: int = 3,
    ) -> None:
        self._city_hubs = city_hubs or CityHubRegistry()
        self._weather_condition = mock_weather_condition
        self._weather_temp_c = mock_weather_temp_c
        self._weather_wind_level = mock_weather_wind_level

    async def search_hubs(self, city: str, query: str) -> list[CityHub]:
        return self._city_hubs.search_hubs(city, query)

    async def search_restaurants(
        self,
        city: str,
        center: Coord,
        radius_m: int = 2000,
        keywords: str | None = None,
    ) -> list[ExternalRestaurant]:
        kw = (keywords or "").strip()
        hot_areas = self._city_hubs.get_hot_areas(city)
        nearest_hub = min(
            hot_areas,
            key=lambda hub: haversine_km(center, hub.coord),
            default=None,
        )
        station_label = nearest_hub.name if nearest_hub else "市中心站"
        area_label = nearest_hub.business_area if nearest_hub else "中心商圈"
        indexed = list(enumerate(_MOCK_TEMPLATES))
        if kw:
            kw_low = kw.lower()
            matching = [
                pair
                for pair in indexed
                if kw_low in pair[1][0].lower() or kw_low in pair[1][1].lower()
            ]
            non_matching = [pair for pair in indexed if pair not in matching]
            selected = (matching + non_matching)[:6]
        else:
            selected = indexed[:6]

        results: list[ExternalRestaurant] = []
        for idx, (name, cuisine, cost, hours, metro_m, rating) in selected:
            offset_lng = ((idx % 3) - 1) * 0.008
            offset_lat = ((idx // 3) - 0.5) * 0.006
            poi_id = f"mock_{city}_{idx}"
            tags = [cuisine, area_label]
            is_kw_match = bool(kw and (kw.lower() in name.lower() or kw.lower() in cuisine.lower()))
            if kw and is_kw_match and kw not in tags:
                tags.append(kw)
            results.append(
                ExternalRestaurant(
                    poi_id=poi_id,
                    name=f"{name}" if not kw else f"{name}·{area_label[:2]}",
                    address=f"{area_label}示例路 {12 + idx * 8} 号",
                    near_station=station_label,
                    coord=Coord(
                        lng=round(center.lng + offset_lng, 5), lat=round(center.lat + offset_lat, 5)
                    ),
                    avg_cost_est=cost,
                    open_hours_raw=hours,
                    cuisine=cuisine,
                    tags=tags,
                    business_area=area_label,
                    metro_distance_m=metro_m,
                    rating=rating,
                    source="mock",
                )
            )
        return results

    async def search_restaurant_by_name(
        self,
        city: str,
        name: str,
    ) -> list[ExternalRestaurant]:
        digest = int(hashlib.sha256(f"{city}:{name}".encode()).hexdigest()[:6], 16)
        dataset = self._city_hubs.resolve_city(city)
        base_lng = dataset.hubs[0].lng if dataset and dataset.hubs else 116.404
        base_lat = dataset.hubs[0].lat if dataset and dataset.hubs else 39.915
        return [
            ExternalRestaurant(
                poi_id=f"mock_name_{digest}",
                name=name.strip(),
                address=f"{dataset.city_name if dataset else city}示例街 {digest % 99 + 1} 号",
                near_station=dataset.hubs[0].name if dataset and dataset.hubs else "中心站",
                coord=Coord(
                    lng=round(base_lng + ((digest % 40) - 20) * 0.002, 5),
                    lat=round(base_lat + ((digest % 30) - 15) * 0.002, 5),
                ),
                avg_cost_est=None,
                open_hours_raw=None,
                cuisine="家常菜",
                tags=["家常菜"],
                business_area="自定义添加",
                metro_distance_m=280,
                rating=4.3,
                source="mock",
            )
        ]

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
        dist_km = max(0.3, haversine_km(origin, dest))
        if mode == TravelMode.WALKING:
            mins = max(4, math.ceil(dist_km / 0.075))
            walk_m = int(dist_km * 1000)
            fare = 0.0
        elif mode == TravelMode.BICYCLING:
            mins = max(4, math.ceil(dist_km / 0.22))
            walk_m = 80
            fare = 1.5
        elif mode == TravelMode.DRIVING:
            mins = max(6, math.ceil(dist_km / 0.42 + 4))
            walk_m = 100
            fare = round(max(13.0, 13.0 + max(0.0, dist_km - 3.0) * 2.6), 1)
        else:
            mins = max(8, math.ceil(dist_km / 0.35 + 8))
            walk_m = min(1100, int(250 + dist_km * 45))
            fare = float(min(8, max(3, int(3 + dist_km // 6))))
        return RouteResult(
            duration_min=mins,
            walk_distance_m=walk_m,
            transit_cost_yuan=fare,
            mode=mode,
            source="mock",
            summary=f"模拟估算约 {dist_km:.1f} km",
        )

    async def get_forecast(
        self,
        city_adcode: str,
        target_time: datetime,
    ) -> WeatherForecast:
        dataset = None
        for item in self._city_hubs.list_cities():
            if item["adcode"] == city_adcode:
                dataset = item
                break
        return WeatherForecast(
            adcode=city_adcode,
            city_name=dataset["city_name"] if dataset else city_adcode,
            condition_text=self._weather_condition,
            temperature_c=self._weather_temp_c,
            wind_level=self._weather_wind_level,
            forecast_date=target_time.strftime("%Y-%m-%d"),
            source="mock",
            fetched_at=datetime.now(UTC),
        )
