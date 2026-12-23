from datetime import datetime, timedelta, timezone

from app.engine.types import TravelMode
from app.services.export import build_calendar_ics, build_navigation_links

CST = timezone(timedelta(hours=8))


def test_navigation_links_use_gcj02_amap_default_and_fallbacks() -> None:
    links = build_navigation_links("青禾砂锅", 116.404, 39.915, TravelMode.TRANSIT)
    assert "uri.amap.com/navigation" in links["amap"]
    assert "coordinate=gaode" in links["amap"]
    assert "mode=bus" in links["amap"]
    assert "coord_type=gcj02" in links["baidu"]
    assert "apis.map.qq.com" in links["tencent"]

    no_coord = build_navigation_links("青禾砂锅", None, None)
    assert "uri.amap.com/search" in no_coord["amap"]


def test_calendar_ics_contains_no_private_origin_or_budget_cap() -> None:
    ics = build_calendar_ics(
        uid="gather-123",
        title="周五晚餐",
        restaurant_name="青禾砂锅",
        address="西桥路 66 号",
        start_time=datetime(2026, 12, 25, 19, 5, tzinfo=CST),
        duration_min=90,
        avg_cost_est=72,
    )
    assert "BEGIN:VCALENDAR" in ics
    assert "BEGIN:VEVENT" in ics
    assert "DTSTART:20261225T110500Z" in ics
    assert "DTEND:20261225T123500Z" in ics
    assert "青禾砂锅" in ics
    assert "小满" not in ics
    assert "80 元" not in ics
