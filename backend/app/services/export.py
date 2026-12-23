from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from app.engine.types import TravelMode

_AMAP_MODE_MAP = {
    TravelMode.TRANSIT: "bus",
    TravelMode.DRIVING: "car",
    TravelMode.WALKING: "walk",
    TravelMode.BICYCLING: "ride",
}
_BAIDU_MODE_MAP = {
    TravelMode.TRANSIT: "transit",
    TravelMode.DRIVING: "driving",
    TravelMode.WALKING: "walking",
    TravelMode.BICYCLING: "riding",
}
_TENCENT_MODE_MAP = {
    TravelMode.TRANSIT: "bus",
    TravelMode.DRIVING: "drive",
    TravelMode.WALKING: "walk",
    TravelMode.BICYCLING: "bike",
}


def build_navigation_links(
    name: str,
    lng: float | None,
    lat: float | None,
    mode: TravelMode = TravelMode.TRANSIT,
) -> dict[str, str]:
    """Build zero-API-cost deep links (AMap default + Baidu/Tencent fallbacks)."""
    encoded = quote(name.strip(), safe="")
    if lng is None or lat is None:
        return {
            "amap": f"https://uri.amap.com/search?keyword={encoded}",
            "baidu": f"https://map.baidu.com/search/{encoded}",
            "tencent": f"https://map.qq.com/?keyword={encoded}",
        }
    return {
        "amap": (
            f"https://uri.amap.com/navigation?to={lng:.6f},{lat:.6f},{encoded}"
            f"&mode={_AMAP_MODE_MAP[mode]}&coordinate=gaode&callnative=1"
        ),
        "baidu": (
            f"https://api.map.baidu.com/direction?destination=latlng:{lat:.6f},{lng:.6f}"
            f"|name:{encoded}&mode={_BAIDU_MODE_MAP[mode]}&output=html&coord_type=gcj02"
        ),
        "tencent": (
            f"https://apis.map.qq.com/uri/v1/routeplan?type={_TENCENT_MODE_MAP[mode]}"
            f"&to={encoded}&tocoord={lat:.6f},{lng:.6f}&policy=0"
        ),
    }


def _escape_ics_text(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def build_calendar_ics(
    *,
    uid: str,
    title: str,
    restaurant_name: str,
    address: str,
    start_time: datetime,
    duration_min: int = 90,
    avg_cost_est: int | None = None,
) -> str:
    """Generate RFC 5545 iCalendar string containing zero personal origins or budgets."""
    if start_time.tzinfo is None:
        start_utc = start_time.replace(tzinfo=UTC)
    else:
        start_utc = start_time.astimezone(UTC)
    end_utc = start_utc + timedelta(minutes=duration_min)
    dtstamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    dtstart = start_utc.strftime("%Y%m%dT%H%M%SZ")
    dtend = end_utc.strftime("%Y%m%dT%H%M%SZ")

    location = f"{restaurant_name} {address}".strip()
    desc_parts = [f"聚餐地点：{location}"]
    if avg_cost_est is not None:
        desc_parts.append(f"预计人均：约 {avg_cost_est} 元（估算值，以实际消费为准）")
    desc_parts.append("由「碰个面」生成，不含任何个人出发地或预算信息。")
    description = _escape_ics_text("\n".join(desc_parts))

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Penggemian//Meetup Planner//ZH",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{_escape_ics_text(uid)}@penggemian",
        f"DTSTAMP:{dtstamp}",
        f"DTSTART:{dtstart}",
        f"DTEND:{dtend}",
        f"SUMMARY:{_escape_ics_text(f'{title} · {restaurant_name}')}",
        f"LOCATION:{_escape_ics_text(location)}",
        f"DESCRIPTION:{description}",
        "END:VEVENT",
        "END:VCALENDAR",
        "",
    ]
    return "\r\n".join(lines)
