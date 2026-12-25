from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.templates import render_group_message
from app.core.security import FieldEncryptor
from app.engine.types import (
    DecisionResult,
    MemberInput,
    ParticipantStatus,
    RestaurantInput,
    RouteInput,
    TravelMode,
)
from app.engine.weather_impact import assess_weather_impact
from app.models.gathering import Gathering
from app.models.participant import Participant
from app.models.restaurant import CandidateRestaurant, RouteEstimate
from app.providers.city_hubs import CityHubRegistry, Coord
from app.providers.factory import ProviderBundle
from app.services.gathering import GatheringService, ensure_tz


class WeatherAnalysisService:
    """On-demand online weather analysis (30m cache, zero polling/external push)."""

    def __init__(
        self,
        *,
        encryptor: FieldEncryptor,
        city_hubs: CityHubRegistry,
        providers: ProviderBundle,
        gathering_service: GatheringService,
    ) -> None:
        self._encryptor = encryptor
        self._city_hubs = city_hubs
        self._providers = providers
        self._gathering_service = gathering_service

    async def analyze(
        self,
        session: AsyncSession,
        gathering: Gathering,
    ) -> dict[str, Any]:
        meta = self._city_hubs.resolve_city_meta(gathering.city)
        participants = list(
            (
                await session.execute(
                    select(Participant).where(Participant.gathering_id == gathering.id)
                )
            ).scalars()
        )
        if meta is not None:
            city_code, adcode = meta
        else:
            city_code, adcode = "010", "110000"
            for p in participants:
                if not p.origin_encrypted:
                    continue
                origin = self._encryptor.decrypt_json(p.origin_encrypted)
                cc = str(origin.get("city_code") or "").strip()
                ac = str(origin.get("adcode") or "").strip()
                if cc or ac:
                    city_code = cc or city_code
                    adcode = ac or adcode
                    break
        target_time: datetime = ensure_tz(gathering.target_time)
        forecast = await self._providers.weather.get_forecast(adcode, target_time)
        restaurants = list(
            (
                await session.execute(
                    select(CandidateRestaurant).where(
                        CandidateRestaurant.gathering_id == gathering.id
                    )
                )
            ).scalars()
        )
        routes = list(
            (
                await session.execute(
                    select(RouteEstimate).where(RouteEstimate.gathering_id == gathering.id)
                )
            ).scalars()
        )
        snapshot = await self._gathering_service.get_latest_snapshot(session, gathering.id)
        decision = DecisionResult.model_validate(snapshot.result_payload) if snapshot else None
        target_rest_id = (
            str(gathering.confirmed_restaurant_id)
            if gathering.confirmed_restaurant_id
            else (decision.recommended.restaurant_id if decision and decision.recommended else None)
        )
        target_rest = next((r for r in restaurants if str(r.id) == target_rest_id), None)

        members_in = [
            MemberInput(
                id=str(p.id),
                display_name=p.display_name,
                earliest_departure_at=ensure_tz(p.earliest_departure_at),
                travel_mode=TravelMode(p.travel_mode),
                status=(
                    ParticipantStatus.WITHDRAWN
                    if p.status == "withdrawn"
                    else ParticipantStatus.ACTIVE
                ),
            )
            for p in participants
        ]
        rests_in = [
            RestaurantInput(
                id=str(r.id),
                name=r.name,
                metro_distance_m=r.metro_distance_m,
            )
            for r in restaurants
        ]
        routes_in = [
            RouteInput(
                restaurant_id=str(rt.restaurant_id),
                member_id=str(rt.participant_id),
                duration_min=rt.duration_min,
                walk_distance_m=rt.walk_distance_m,
                mode=TravelMode(rt.mode),
            )
            for rt in routes
        ]

        from app.engine.types import WeatherInput

        impact = assess_weather_impact(
            weather=WeatherInput(
                condition_text=forecast.condition_text,
                temperature_c=forecast.temperature_c,
                wind_level=forecast.wind_level,
            ),
            members=members_in,
            routes=routes_in,
            restaurants=rests_in,
            target_restaurant_id=target_rest_id,
        )

        # Compute online alternative transit/driving estimates without leaking origins.
        alternatives: list[dict[str, Any]] = []
        p_by_id = {str(p.id): p for p in participants}
        if impact.impacted and target_rest and target_rest.coord_lng and target_rest.coord_lat:
            dest = Coord(lng=target_rest.coord_lng, lat=target_rest.coord_lat)
            for item in impact.impacted_members:
                part = p_by_id.get(item.member_id)
                if not part or not part.origin_encrypted:
                    continue
                origin_data = self._encryptor.decrypt_json(part.origin_encrypted)
                origin = Coord(lng=float(origin_data["lng"]), lat=float(origin_data["lat"]))
                transit_res = await self._providers.routing.estimate_route(
                    origin,
                    dest,
                    city_code,
                    TravelMode.TRANSIT,
                    ensure_tz(part.earliest_departure_at),
                    dest_id=target_rest.poi_id or str(target_rest.id),
                )
                driving_res = await self._providers.routing.estimate_route(
                    origin,
                    dest,
                    city_code,
                    TravelMode.DRIVING,
                    ensure_tz(part.earliest_departure_at),
                    dest_id=target_rest.poi_id or str(target_rest.id),
                )
                alternatives.append(
                    {
                        "member_id": item.member_id,
                        "display_name": item.display_name,
                        "current_mode": item.current_mode.value,
                        "walk_distance_m": item.walk_distance_m,
                        "transit_duration_min": transit_res.duration_min,
                        "driving_duration_min": driving_res.duration_min,
                        "reason": item.reason,
                    }
                )

        shelter_options = [
            {
                "restaurant_id": str(r.id),
                "name": r.name,
                "near_station": r.near_station,
                "metro_distance_m": r.metro_distance_m,
                "avg_cost_est": r.avg_cost_est,
            }
            for r in restaurants
            if str(r.id) in set(impact.shelter_restaurant_ids)
        ]

        weather_tip = (
            f"当天预报{forecast.condition_text}，露天步行/骑行的朋友注意带伞或改乘地铁/打车"
            if impact.is_severe
            else None
        )
        weather_group_message = (
            render_group_message(decision, target_time=target_time, weather_tip=weather_tip)
            if decision
            else None
        )

        return {
            "forecast": forecast.model_dump(mode="json"),
            "is_severe": impact.is_severe,
            "severity_reasons": impact.severity_reasons,
            "impacted": impact.impacted,
            "advice": impact.advice,
            "mode_alternatives": alternatives,
            "shelter_restaurants": shelter_options,
            "weather_group_message": weather_group_message,
        }
