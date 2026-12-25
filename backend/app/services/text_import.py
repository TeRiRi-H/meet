import re
from urllib.parse import parse_qs, unquote, urlparse

from pydantic import BaseModel, Field

from app.agent.llm_client import OpenAICompatibleClient
from app.core.logging import get_logger

logger = get_logger(__name__)

MAX_BATCH_IMPORT = 5

_BRACKET_RE = re.compile(r"[【「『]([^【】「」『』]{2,40})[】」』]")
_COST_RE = re.compile(
    r"(?:人均|约|大概|¥|￥)\s*[:：]?\s*(\d{2,4})\s*(?:元|/|块)?"
    r"|(\d{2,4})\s*(?:元/人|/人|块/人)"
)
_URL_RE = re.compile(r"https?://[^\s<>\"'）)]+")
_COORD_RE = re.compile(r"(-?\d{2,3}\.\d{3,})\s*[,，]\s*(-?\d{1,2}\.\d{3,})")
_LIST_PREFIX_RE = re.compile(
    r"^(?:\d{1,2}[\.、\)]\s*|[•·\-\*]\s*|第[一二三四五六七八九十]+家[：:\s]*)"
)
_AREA_PAREN_RE = re.compile(r"[（(]([^（）()]{2,20})[）)]\s*$")
_IGNORE_TOKENS = {
    "大众点评",
    "美团",
    "高德地图",
    "高德",
    "百度地图",
    "点击查看",
    "复制口令",
    "打开APP",
    "推荐",
    "分享",
    "美食",
    "聚餐",
    "晚餐",
    "午餐",
}


class ParsedRestaurantCandidate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    area_hint: str | None = None
    avg_cost_hint: int | None = None
    coord_lng: float | None = None
    coord_lat: float | None = None
    source_pattern: str = "list"


def _extract_cost(text: str) -> int | None:
    match = _COST_RE.search(text)
    if not match:
        return None
    raw = match.group(1) or match.group(2)
    if not raw:
        return None
    val = int(raw)
    return val if 15 <= val <= 3000 else None


def _clean_name(raw: str) -> tuple[str, str | None]:
    name = raw.strip().strip("《》【】「」『』\"'，,。；;、:：!！?？")
    name = _URL_RE.sub("", name).strip()
    name = re.split(r"\s*(?:人均|¥|￥|地址|电话|评分|距|营业)", name)[0].strip()
    area_hint: str | None = None
    paren = _AREA_PAREN_RE.search(name)
    if paren:
        area_hint = paren.group(1).strip()
        name = _AREA_PAREN_RE.sub("", name).strip()
    return name, area_hint


def _is_valid_name(name: str) -> bool:
    if len(name) < 2 or len(name) > 36:
        return False
    if name in _IGNORE_TOKENS:
        return False
    if name.startswith("http") or re.fullmatch(r"[\d\s\W]+", name):
        return False
    return not any(skip in name for skip in ("打开大众点评", "复制这段", "长按复制", "分享给你"))


def _extract_from_urls(text: str) -> list[ParsedRestaurantCandidate]:
    results: list[ParsedRestaurantCandidate] = []
    for raw_url in _URL_RE.findall(text):
        parsed = urlparse(raw_url)
        qs = parse_qs(parsed.query)
        name_val = None
        for key in ("name", "q", "keyword", "keywords", "to"):
            vals = qs.get(key)
            if vals and vals[0].strip():
                candidate_str = unquote(vals[0]).strip()
                # Handle AMap "lng,lat,name" format.
                if key == "to" and candidate_str.count(",") >= 2:
                    parts = candidate_str.split(",", 2)
                    candidate_str = parts[2].strip()
                name_val = candidate_str
                break
        if not name_val:
            continue
        lng: float | None = None
        lat: float | None = None
        for coord_key in ("to", "location", "tocoord", "position"):
            vals = qs.get(coord_key)
            if vals:
                cm = _COORD_RE.search(unquote(vals[0]))
                if cm:
                    a, b = float(cm.group(1)), float(cm.group(2))
                    # In China, lng is ~73..135 and lat is ~18..54.
                    if 70.0 <= a <= 140.0 and 15.0 <= b <= 55.0:
                        lng, lat = a, b
                    elif 70.0 <= b <= 140.0 and 15.0 <= a <= 55.0:
                        lng, lat = b, a
                    break
        cleaned, area_hint = _clean_name(name_val)
        if _is_valid_name(cleaned):
            results.append(
                ParsedRestaurantCandidate(
                    name=cleaned,
                    area_hint=area_hint,
                    coord_lng=lng,
                    coord_lat=lat,
                    avg_cost_hint=_extract_cost(text),
                    source_pattern="amap_link",
                )
            )
    return results


def parse_restaurant_rules(raw_text: str) -> list[ParsedRestaurantCandidate]:
    """Deterministic rule parser for group-chat lists, Dianping/Meituan shares & AMap links."""
    if not raw_text or not raw_text.strip():
        return []

    found: list[ParsedRestaurantCandidate] = []
    seen: set[str] = set()

    def _add(item: ParsedRestaurantCandidate) -> None:
        key = item.name.lower()
        if key in seen or len(found) >= MAX_BATCH_IMPORT:
            return
        seen.add(key)
        found.append(item)

    # 1. URL query extraction (AMap / map deep links)
    for item in _extract_from_urls(raw_text):
        _add(item)

    # 2. Line-by-line extraction for Dianping brackets or numbered group-chat lists
    lines = [line.strip() for line in re.split(r"[\r\n]+", raw_text) if line.strip()]
    for line in lines:
        if len(found) >= MAX_BATCH_IMPORT:
            break
        line_cost = _extract_cost(line)
        coord_match = _COORD_RE.search(line)
        lng = lat = None
        if coord_match:
            a, b = float(coord_match.group(1)), float(coord_match.group(2))
            if 70.0 <= a <= 140.0 and 15.0 <= b <= 55.0:
                lng, lat = a, b

        brackets = _BRACKET_RE.findall(line)
        if brackets:
            for br in brackets:
                cleaned, area_hint = _clean_name(br)
                if _is_valid_name(cleaned):
                    _add(
                        ParsedRestaurantCandidate(
                            name=cleaned,
                            area_hint=area_hint,
                            avg_cost_hint=line_cost,
                            coord_lng=lng,
                            coord_lat=lat,
                            source_pattern="dianping_share",
                        )
                    )
            continue

        stripped = _LIST_PREFIX_RE.sub("", line).strip()
        is_list_item = stripped != line
        if is_list_item or (len(lines) > 1 and len(stripped) <= 40):
            cleaned, area_hint = _clean_name(stripped)
            if _is_valid_name(cleaned):
                _add(
                    ParsedRestaurantCandidate(
                        name=cleaned,
                        area_hint=area_hint,
                        avg_cost_hint=line_cost,
                        coord_lng=lng,
                        coord_lat=lat,
                        source_pattern="list" if is_list_item else "line",
                    )
                )

    # 3. Single-line fallback: "去XX、YY或者ZZ" or bracket-free short text
    if not found:
        parts = re.split(r"[、，,;；]|(?:或者|还是)", _URL_RE.sub("", raw_text))
        for part in parts:
            cost = _extract_cost(part)
            stripped_part = re.sub(r"^(?:我想去|我们去|不如去|推荐|试试)", "", part)
            cleaned, area_hint = _clean_name(stripped_part)
            if _is_valid_name(cleaned):
                _add(
                    ParsedRestaurantCandidate(
                        name=cleaned,
                        area_hint=area_hint,
                        avg_cost_hint=cost,
                        source_pattern="inline",
                    )
                )
            if len(found) >= MAX_BATCH_IMPORT:
                break

    return found[:MAX_BATCH_IMPORT]


async def parse_restaurant_text(
    raw_text: str,
    llm_client: OpenAICompatibleClient | None = None,
) -> tuple[list[ParsedRestaurantCandidate], bool]:
    """Parse candidate restaurants using rules first, falling back to optional LLM."""
    rule_hits = parse_restaurant_rules(raw_text)
    if rule_hits:
        return rule_hits, False

    if llm_client is None or not getattr(llm_client, "is_configured", False):
        return [], False

    try:
        data = await llm_client.complete_json(
            system_prompt=(
                "从用户粘贴的群聊或分享文案中提取最多5家餐厅名称。"
                '只输出 JSON 对象：{"items":[{"name":"店名","avg_cost_hint":null}]}。'
                "不要编造坐标或不存在的店名。"
            ),
            user_prompt=raw_text[:2000],
        )
        items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(items, list):
            return [], True
        out: list[ParsedRestaurantCandidate] = []
        seen: set[str] = set()
        for entry in items:
            if not isinstance(entry, dict):
                continue
            cleaned, area_hint = _clean_name(str(entry.get("name", "")))
            if not _is_valid_name(cleaned) or cleaned.lower() in seen:
                continue
            seen.add(cleaned.lower())
            cost_raw = entry.get("avg_cost_hint")
            cost_val = (
                int(cost_raw)
                if isinstance(cost_raw, int | float) and 15 <= int(cost_raw) <= 3000
                else None
            )
            out.append(
                ParsedRestaurantCandidate(
                    name=cleaned,
                    area_hint=area_hint,
                    avg_cost_hint=cost_val,
                    source_pattern="llm_extract",
                )
            )
            if len(out) >= MAX_BATCH_IMPORT:
                break
        return out, True
    except Exception as exc:
        logger.warning("llm_restaurant_extract_failed: %s", type(exc).__name__)
        return [], False
