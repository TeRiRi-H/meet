import re
from datetime import datetime, timedelta

from app.engine.types import (
    CheckStatus,
    ConstraintCheck,
    ConstraintLevel,
    MemberInput,
    MemberRouteEval,
    OpenWindow,
    RestaurantEval,
    RestaurantInput,
    RouteInput,
)

_TIME_RANGE_RE = re.compile(r"(\d{1,2}):(\d{2})\s*[-–~至]\s*(\d{1,2}):(\d{2})")
_DIETARY_CONFLICT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "清真": ("猪肉", "猪脚", "五花肉", "排骨", "烤猪", "卤猪"),
    "素食": ("牛排", "烤肉", "炸鸡", "海鲜", "烧烤", "涮肉", "羊蝎子", "火锅"),
    "不吃辣": ("川菜", "湘菜", "麻辣", "重辣", "重庆火锅", "冒菜"),
    "不吃海鲜": ("海鲜", "日料刺身", "生蚝", "小龙虾", "蟹煲"),
}


def parse_open_windows(raw: str | None) -> list[OpenWindow] | None:
    if not raw:
        return None
    windows: list[OpenWindow] = []
    for match in _TIME_RANGE_RE.finditer(raw):
        sh, sm, eh, em = (int(group) for group in match.groups())
        if not (0 <= sh <= 23 and 0 <= sm <= 59 and 0 <= eh <= 23 and 0 <= em <= 59):
            return None
        start = sh * 60 + sm
        end = eh * 60 + em
        if end <= start:
            end += 24 * 60
        windows.append(OpenWindow(start_minute=start, end_minute=end))
    return windows or None


def compute_effective_budget(members: list[MemberInput]) -> tuple[int | None, list[str]]:
    must_budgets = [
        (m.budget_max, m.id)
        for m in members
        if m.budget_level == ConstraintLevel.MUST and m.budget_max is not None
    ]
    if not must_budgets:
        return None, []
    min_cap = min(cap for cap, _ in must_budgets)
    owner_ids = [mid for cap, mid in must_budgets if cap == min_cap]
    return min_cap, owner_ids


def evaluate_member_routes(
    restaurant: RestaurantInput,
    members: list[MemberInput],
    route_index: dict[tuple[str, str], RouteInput],
    target_time: datetime,
) -> tuple[list[MemberRouteEval], list[str]]:
    evals: list[MemberRouteEval] = []
    missing_member_ids: list[str] = []
    for member in members:
        route = route_index.get((restaurant.id, member.id))
        if route is None or route.duration_min is None:
            missing_member_ids.append(member.id)
            evals.append(
                MemberRouteEval(
                    member_id=member.id,
                    display_name=member.display_name,
                    duration_min=None,
                    eta=None,
                    late_by_min=0,
                    walk_distance_m=route.walk_distance_m if route else None,
                    mode=route.mode if route else member.travel_mode,
                )
            )
            continue
        eta = member.earliest_departure_at + timedelta(minutes=route.duration_min)
        late_by = max(0, int((eta - target_time).total_seconds() // 60))
        evals.append(
            MemberRouteEval(
                member_id=member.id,
                display_name=member.display_name,
                duration_min=route.duration_min,
                eta=eta,
                late_by_min=late_by,
                walk_distance_m=route.walk_distance_m,
                mode=route.mode,
            )
        )
    return evals, missing_member_ids


def _check_arrival(
    member_routes: list[MemberRouteEval],
    missing_member_ids: list[str],
    target_time: datetime,
) -> ConstraintCheck:
    if missing_member_ids:
        return ConstraintCheck(
            kind="arrival_time",
            level=ConstraintLevel.MUST,
            status=CheckStatus.UNVERIFIED,
            message="部分成员路线耗时缺失，待确认",
            affected_member_ids=missing_member_ids,
            missing_field="route_duration_min",
            hint="可重新查询路线或手动补填预计耗时",
        )
    late_members = [item for item in member_routes if item.late_by_min > 0]
    if not late_members:
        return ConstraintCheck(
            kind="arrival_time",
            level=ConstraintLevel.MUST,
            status=CheckStatus.SATISFIED,
            message=f"全员可在 {target_time.strftime('%H:%M')} 前到达",
        )
    worst = max(late_members, key=lambda item: item.late_by_min)
    return ConstraintCheck(
        kind="arrival_time",
        level=ConstraintLevel.MUST,
        status=CheckStatus.VIOLATED,
        message=f"预计最晚迟到 {worst.late_by_min} 分钟",
        delta=worst.late_by_min,
        affected_member_ids=[item.member_id for item in late_members],
    )


def _check_budget(
    restaurant: RestaurantInput,
    effective_budget_max: int | None,
    budget_owner_ids: list[str],
    privacy_mode: bool,
) -> ConstraintCheck | None:
    if effective_budget_max is None:
        return None
    if restaurant.avg_cost_est is None:
        return ConstraintCheck(
            kind="budget",
            level=ConstraintLevel.MUST,
            status=CheckStatus.UNVERIFIED,
            message="预计人均缺失，待确认",
            missing_field="avg_cost_est",
            hint="点击「补全」填写人均消费估算",
        )
    if restaurant.avg_cost_est <= effective_budget_max:
        return ConstraintCheck(
            kind="budget",
            level=ConstraintLevel.MUST,
            status=CheckStatus.SATISFIED,
            message=f"预计人均 {restaurant.avg_cost_est} 元，符合上限 {effective_budget_max} 元",
        )
    over = restaurant.avg_cost_est - effective_budget_max
    affected = [] if privacy_mode else budget_owner_ids
    return ConstraintCheck(
        kind="budget",
        level=ConstraintLevel.MUST,
        status=CheckStatus.VIOLATED,
        message=f"预计人均 {restaurant.avg_cost_est} 元，高于当前预算上限 {over} 元",
        delta=over,
        affected_member_ids=affected,
    )


def _check_open_hours(
    restaurant: RestaurantInput,
    member_routes: list[MemberRouteEval],
    target_time: datetime,
    dining_duration_min: int,
) -> ConstraintCheck:
    windows = restaurant.open_windows or parse_open_windows(restaurant.open_hours_raw)
    if not windows:
        return ConstraintCheck(
            kind="open_hours",
            level=ConstraintLevel.MUST,
            status=CheckStatus.UNVERIFIED,
            message="营业时间缺失或无法解析，待确认",
            missing_field="open_hours_raw",
            hint="请核对营业时间或点击「补全」录入",
        )
    etas = [item.eta for item in member_routes if item.eta is not None]
    start_dt = min(etas) if etas else target_time
    end_dt = target_time + timedelta(minutes=dining_duration_min)
    if target_time.tzinfo is not None:
        start_dt = start_dt.astimezone(target_time.tzinfo)
        end_dt = end_dt.astimezone(target_time.tzinfo)
    req_start = start_dt.hour * 60 + start_dt.minute
    req_end = end_dt.hour * 60 + end_dt.minute
    if req_end < req_start:
        req_end += 24 * 60
    covered = any(w.start_minute <= req_start and w.end_minute >= req_end for w in windows)
    if covered:
        return ConstraintCheck(
            kind="open_hours",
            level=ConstraintLevel.MUST,
            status=CheckStatus.SATISFIED,
            message="营业时间覆盖预计到店与用餐时段",
        )
    return ConstraintCheck(
        kind="open_hours",
        level=ConstraintLevel.MUST,
        status=CheckStatus.VIOLATED,
        message=f"营业时间（{restaurant.open_hours_raw or '未知'}）无法覆盖完整用餐时段",
    )


def _check_dietary(restaurant: RestaurantInput, members: list[MemberInput]) -> ConstraintCheck:
    must_rules = [
        (rule, m.id)
        for m in members
        if m.dietary_level == ConstraintLevel.MUST
        for rule in m.dietary_restrictions
        if rule.strip()
    ]
    if not must_rules:
        return ConstraintCheck(
            kind="dietary",
            level=ConstraintLevel.ANY,
            status=CheckStatus.SATISFIED,
            message="无硬性饮食限制",
        )
    haystack = " ".join([restaurant.name, restaurant.cuisine, *restaurant.tags]).lower()
    if not restaurant.tags and not restaurant.cuisine:
        return ConstraintCheck(
            kind="dietary",
            level=ConstraintLevel.MUST,
            status=CheckStatus.UNVERIFIED,
            message="缺少菜系与特色标签，饮食限制待向店家确认",
            missing_field="tags",
            hint="建议电话或点评核实菜单后再确认",
        )
    for rule, member_id in must_rules:
        keywords = _DIETARY_CONFLICT_KEYWORDS.get(rule.strip(), ())
        if any(kw.lower() in haystack for kw in keywords):
            return ConstraintCheck(
                kind="dietary",
                level=ConstraintLevel.MUST,
                status=CheckStatus.VIOLATED,
                message=f"餐厅类型可能冲突「{rule}」要求",
                affected_member_ids=[member_id],
            )
    return ConstraintCheck(
        kind="dietary",
        level=ConstraintLevel.MUST,
        status=CheckStatus.SATISFIED,
        message="未发现与已声明忌口的明显冲突",
    )


def _compute_prefer_score(
    restaurant: RestaurantInput,
    members: list[MemberInput],
    preferred_cuisines: list[str],
) -> int:
    score = 0
    for member in members:
        if (
            member.budget_level == ConstraintLevel.PREFER
            and member.budget_max is not None
            and restaurant.avg_cost_est is not None
            and restaurant.avg_cost_est <= member.budget_max
        ):
            score += 2
    haystack = " ".join([restaurant.cuisine, *restaurant.tags]).lower()
    for cuisine in preferred_cuisines:
        if cuisine.strip().lower() in haystack:
            score += 1
    return score


def evaluate_restaurant(
    restaurant: RestaurantInput,
    members: list[MemberInput],
    route_index: dict[tuple[str, str], RouteInput],
    target_time: datetime,
    dining_duration_min: int,
    effective_budget_max: int | None,
    budget_owner_ids: list[str],
    privacy_mode: bool,
    preferred_cuisines: list[str],
) -> RestaurantEval:
    member_routes, missing_ids = evaluate_member_routes(
        restaurant, members, route_index, target_time
    )
    checks: list[ConstraintCheck] = [
        _check_arrival(member_routes, missing_ids, target_time),
        _check_open_hours(restaurant, member_routes, target_time, dining_duration_min),
        _check_dietary(restaurant, members),
    ]
    budget_check = _check_budget(restaurant, effective_budget_max, budget_owner_ids, privacy_mode)
    if budget_check is not None:
        checks.append(budget_check)

    known_durations = [item.duration_min for item in member_routes if item.duration_min is not None]
    known_etas = [item.eta for item in member_routes if item.eta is not None]
    max_duration = max(known_durations) if known_durations and not missing_ids else None
    total_duration = sum(known_durations) if known_durations and not missing_ids else None
    latest_eta = max(known_etas) if known_etas and not missing_ids else None

    has_must_violation = any(
        check.level == ConstraintLevel.MUST and check.status == CheckStatus.VIOLATED
        for check in checks
    )
    unverified_must_count = sum(
        1
        for check in checks
        if check.level == ConstraintLevel.MUST and check.status == CheckStatus.UNVERIFIED
    )

    return RestaurantEval(
        restaurant_id=restaurant.id,
        name=restaurant.name,
        address=restaurant.address,
        near_station=restaurant.near_station,
        avg_cost_est=restaurant.avg_cost_est,
        cost_source=restaurant.cost_source,
        open_hours_raw=restaurant.open_hours_raw,
        metro_distance_m=restaurant.metro_distance_m,
        source=restaurant.source,
        member_routes=member_routes,
        max_duration_min=max_duration,
        total_duration_min=total_duration,
        latest_eta=latest_eta,
        checks=checks,
        has_must_violation=has_must_violation,
        unverified_must_count=unverified_must_count,
        prefer_score=_compute_prefer_score(restaurant, members, preferred_cuisines),
    )
