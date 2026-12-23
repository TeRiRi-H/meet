from datetime import datetime

from app.engine.demo_data import CST, build_demo_restaurants
from app.engine.types import MemberInput, RouteInput, TravelMode, WeatherInput
from app.engine.weather_impact import assess_weather_impact


def test_severe_rain_impacts_walker_and_cyclist_and_finds_shelters() -> None:
    members = [
        MemberInput(
            id="m1",
            display_name="小满",
            earliest_departure_at=datetime(2026, 12, 25, 18, 15, tzinfo=CST),
            travel_mode=TravelMode.WALKING,
        ),
        MemberInput(
            id="m2",
            display_name="阿哲",
            earliest_departure_at=datetime(2026, 12, 25, 18, 10, tzinfo=CST),
            travel_mode=TravelMode.BICYCLING,
        ),
    ]
    routes = [
        RouteInput(
            restaurant_id="rest_old_place",
            member_id="m1",
            duration_min=18,
            walk_distance_m=1200,
            mode=TravelMode.WALKING,
        ),
        RouteInput(
            restaurant_id="rest_old_place",
            member_id="m2",
            duration_min=15,
            walk_distance_m=100,
            mode=TravelMode.BICYCLING,
        ),
    ]
    res = assess_weather_impact(
        weather=WeatherInput(condition_text="中雨", temperature_c=14, wind_level=4),
        members=members,
        routes=routes,
        restaurants=build_demo_restaurants(),
        target_restaurant_id="rest_old_place",
    )
    assert res.is_severe is True
    assert res.impacted is True
    assert {m.member_id for m in res.impacted_members} == {"m1", "m2"}
    assert "rest_qinghe" in res.shelter_restaurant_ids
    assert "rest_old_place" not in res.shelter_restaurant_ids


def test_mild_weather_not_severe() -> None:
    res = assess_weather_impact(
        weather=WeatherInput(condition_text="多云", temperature_c=20, wind_level=2),
        members=[],
        routes=[],
        restaurants=build_demo_restaurants(),
    )
    assert res.is_severe is False
    assert res.impacted is False
