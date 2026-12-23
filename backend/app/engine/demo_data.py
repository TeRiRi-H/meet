from datetime import datetime, timedelta, timezone

from app.engine.types import (
    ConstraintLevel,
    EngineInput,
    MemberInput,
    OpenWindow,
    RestaurantInput,
    RouteInput,
    SortStrategy,
    TravelMode,
)

CST = timezone(timedelta(hours=8))
DEMO_TARGET_TIME = datetime(2026, 12, 25, 19, 0, tzinfo=CST)


def build_demo_restaurants() -> list[RestaurantInput]:
    dinner_window = [OpenWindow(start_minute=17 * 60, end_minute=22 * 60)]
    return [
        RestaurantInput(
            id="rest_old_place",
            name="老地方",
            address="东城老街 12 号",
            near_station="东门站 B 口",
            avg_cost_est=76,
            cost_source="demo",
            open_hours_raw="17:00-22:00",
            open_windows=dinner_window,
            open_hours_source="demo",
            tags=["家常菜", "老字号"],
            cuisine="家常菜",
            metro_distance_m=380,
            source="demo",
        ),
        RestaurantInput(
            id="rest_alley",
            name="巷里小馆",
            address="中环巷 8 号",
            near_station="中心站 C 口",
            avg_cost_est=92,
            cost_source="demo",
            open_hours_raw="17:00-22:00",
            open_windows=dinner_window,
            open_hours_source="demo",
            tags=["家常菜", "小馆"],
            cuisine="家常菜",
            metro_distance_m=240,
            source="demo",
        ),
        RestaurantInput(
            id="rest_qinghe",
            name="青禾砂锅",
            address="西桥路 66 号",
            near_station="西桥站 A 口",
            avg_cost_est=72,
            cost_source="demo",
            open_hours_raw="17:00-22:00",
            open_windows=dinner_window,
            open_hours_source="demo",
            tags=["家常菜", "砂锅"],
            cuisine="家常菜",
            metro_distance_m=180,
            source="demo",
        ),
        RestaurantInput(
            id="rest_songfeng",
            name="松风小厨",
            address="南岸路 20 号",
            near_station="南岸站 D 口",
            avg_cost_est=96,
            cost_source="demo",
            open_hours_raw="17:00-22:00",
            open_windows=dinner_window,
            open_hours_source="demo",
            tags=["家常菜", "融合菜"],
            cuisine="家常菜",
            metro_distance_m=260,
            source="demo",
        ),
    ]


def build_demo_routes() -> list[RouteInput]:
    matrix: dict[str, dict[str, int]] = {
        "rest_old_place": {"m_me": 8, "m_xiaoman": 17, "m_azhe": 50},
        "rest_alley": {"m_me": 24, "m_xiaoman": 28, "m_azhe": 29},
        "rest_qinghe": {"m_me": 34, "m_xiaoman": 25, "m_azhe": 24},
        "rest_songfeng": {"m_me": 36, "m_xiaoman": 25, "m_azhe": 15},
    }
    routes: list[RouteInput] = []
    for rest_id, durations in matrix.items():
        for member_id, mins in durations.items():
            routes.append(
                RouteInput(
                    restaurant_id=rest_id,
                    member_id=member_id,
                    duration_min=mins,
                    walk_distance_m=300,
                    mode=TravelMode.TRANSIT,
                    source="demo",
                )
            )
    return routes


def build_demo_engine_input(
    *,
    azhe_delayed: bool = False,
    xiaoman_budget_cap: bool = False,
    strategy: SortStrategy = SortStrategy.MINIMAX,
    prioritize_member_id: str | None = None,
    locked_restaurant_id: str | None = None,
    privacy_mode: bool = False,
) -> EngineInput:
    azhe_depart = (
        datetime(2026, 12, 25, 18, 40, tzinfo=CST)
        if azhe_delayed
        else datetime(2026, 12, 25, 18, 10, tzinfo=CST)
    )
    members = [
        MemberInput(
            id="m_me",
            display_name="我",
            earliest_departure_at=datetime(2026, 12, 25, 18, 10, tzinfo=CST),
        ),
        MemberInput(
            id="m_xiaoman",
            display_name="小满",
            earliest_departure_at=datetime(2026, 12, 25, 18, 15, tzinfo=CST),
            budget_max=80 if xiaoman_budget_cap else None,
            budget_level=ConstraintLevel.MUST if xiaoman_budget_cap else ConstraintLevel.ANY,
        ),
        MemberInput(
            id="m_azhe",
            display_name="阿哲",
            earliest_departure_at=azhe_depart,
        ),
    ]
    return EngineInput(
        target_time=DEMO_TARGET_TIME,
        dining_duration_min=90,
        strategy=strategy,
        prioritize_member_id=prioritize_member_id,
        locked_restaurant_id=locked_restaurant_id,
        privacy_mode=privacy_mode,
        members=members,
        restaurants=build_demo_restaurants(),
        routes=build_demo_routes(),
        preferred_cuisines=["家常菜"],
    )
