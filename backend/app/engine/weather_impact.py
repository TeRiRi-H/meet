from app.engine.types import (
    MemberInput,
    ParticipantStatus,
    RestaurantInput,
    RouteInput,
    TravelMode,
    WeatherImpactResult,
    WeatherInput,
    WeatherMemberImpact,
)

SEVERE_WEATHER_KEYWORDS = ("中雨", "大雨", "暴雨", "雷阵雨", "冰雹", "暴雪", "大雪", "沙尘暴")
WALK_THRESHOLD_M = 800
SHELTER_METRO_DISTANCE_M = 300


def assess_weather_impact(
    weather: WeatherInput,
    members: list[MemberInput],
    routes: list[RouteInput],
    restaurants: list[RestaurantInput],
    target_restaurant_id: str | None = None,
) -> WeatherImpactResult:
    reasons: list[str] = []
    for kw in SEVERE_WEATHER_KEYWORDS:
        if kw in weather.condition_text:
            reasons.append(f"预报有{kw}")
            break
    if weather.wind_level is not None and weather.wind_level >= 6:
        reasons.append(f"大风 {weather.wind_level} 级")
    if weather.temperature_c is not None and weather.temperature_c >= 36:
        reasons.append(f"高温 {weather.temperature_c:.0f}℃")
    if weather.temperature_c is not None and weather.temperature_c <= 0:
        reasons.append(f"低温 {weather.temperature_c:.0f}℃")

    is_severe = bool(reasons)
    shelter_ids = [
        rest.id
        for rest in restaurants
        if rest.metro_distance_m is not None and rest.metro_distance_m <= SHELTER_METRO_DISTANCE_M
    ]
    if not is_severe:
        return WeatherImpactResult(
            is_severe=False,
            severity_reasons=[],
            impacted=False,
            shelter_restaurant_ids=shelter_ids,
            advice="天气适宜，暂无需调整出行方式。",
        )

    route_lookup: dict[tuple[str, str], RouteInput] = {
        (route.restaurant_id, route.member_id): route for route in routes
    }
    impacted_members: list[WeatherMemberImpact] = []
    for member in members:
        if member.status == ParticipantStatus.WITHDRAWN:
            continue
        route = route_lookup.get((target_restaurant_id or "", member.id))
        mode = route.mode if route else member.travel_mode
        walk_m = route.walk_distance_m if route else None
        if mode == TravelMode.BICYCLING:
            impacted_members.append(
                WeatherMemberImpact(
                    member_id=member.id,
                    display_name=member.display_name,
                    current_mode=mode,
                    walk_distance_m=walk_m,
                    reason="原计划骑行，建议改乘地铁或打车",
                )
            )
        elif mode == TravelMode.WALKING and walk_m is not None and walk_m > WALK_THRESHOLD_M:
            impacted_members.append(
                WeatherMemberImpact(
                    member_id=member.id,
                    display_name=member.display_name,
                    current_mode=mode,
                    walk_distance_m=walk_m,
                    reason=f"步行距离约 {walk_m} 米，建议缩短露天步行或改乘地铁/打车",
                )
            )
        elif walk_m is not None and walk_m > WALK_THRESHOLD_M:
            impacted_members.append(
                WeatherMemberImpact(
                    member_id=member.id,
                    display_name=member.display_name,
                    current_mode=mode,
                    walk_distance_m=walk_m,
                    reason=f"含露天步行约 {walk_m} 米，建议优先考虑近地铁备选",
                )
            )

    impacted = bool(impacted_members)
    if impacted:
        advice = (
            f"{'、'.join(reasons)}，建议受影响成员改乘地铁/打车，"
            "或切换距地铁口 300 米内的备选餐厅。"
        )
    else:
        advice = f"{'、'.join(reasons)}，当前路线露天暴露较短，建议携带雨具或保暖衣物。"
    return WeatherImpactResult(
        is_severe=True,
        severity_reasons=reasons,
        impacted=impacted,
        impacted_members=impacted_members,
        shelter_restaurant_ids=shelter_ids,
        advice=advice,
    )
