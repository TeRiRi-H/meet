import math
from datetime import datetime, timedelta

from app.engine.ranker import rank_candidates
from app.engine.types import (
    CheckStatus,
    ConflictOption,
    DecisionResult,
    EngineInput,
    MemberInput,
    OutcomeType,
    ParticipantStatus,
    RestaurantEval,
    RouteInput,
)
from app.engine.validator import compute_effective_budget, evaluate_restaurant

ROUNDING_INTERVAL_MIN = 5
MAX_REASONABLE_DELAY_MIN = 45


def ceil_to_interval(dt: datetime, interval_min: int = ROUNDING_INTERVAL_MIN) -> datetime:
    """Round a timestamp upward to the nearest agreed-meeting interval (default 5 minutes)."""
    total_seconds = dt.minute * 60 + dt.second + dt.microsecond / 1_000_000
    step_seconds = interval_min * 60
    bucket = math.ceil(total_seconds / step_seconds)
    base = dt.replace(minute=0, second=0, microsecond=0)
    return base + timedelta(seconds=bucket * step_seconds)


def _check_status(ev: RestaurantEval, kind: str) -> CheckStatus | None:
    check = next((item for item in ev.checks if item.kind == kind), None)
    return check.status if check else None


def _is_non_arrival_ok(ev: RestaurantEval, ignore_budget: bool = False) -> bool:
    for check in ev.checks:
        if check.kind in {"arrival_time", "commute_limit"}:
            continue
        if ignore_budget and check.kind == "budget":
            continue
        if check.level == "must" and check.status == CheckStatus.VIOLATED:
            return False
    return True


def _build_keep_budget_option(
    evaluated: list[RestaurantEval],
    target_time: datetime,
    effective_budget_max: int | None,
    strict_arrival_time: bool = True,
) -> ConflictOption | None:
    budget_label = (
        f"{effective_budget_max} 元预算" if effective_budget_max is not None else "其他限制"
    )
    if not strict_arrival_time:
        candidates = [
            ev
            for ev in evaluated
            if _is_non_arrival_ok(ev, ignore_budget=False) and ev.max_duration_min is not None
        ]
        if not candidates:
            return None
        best = min(
            candidates,
            key=lambda ev: (
                ev.unverified_must_count,
                max((mr.commute_over_min for mr in ev.member_routes), default=0),
                ev.max_duration_min or 9999,
                ev.avg_cost_est if ev.avg_cost_est is not None else 99999,
            ),
        )
        over = max((mr.commute_over_min for mr in best.member_routes), default=0)
        commute_check = next((c for c in best.checks if c.kind == "commute_limit"), None)
        return ConflictOption(
            option_key="keep_budget",
            title=f"保留 {budget_label}",
            restaurant_id=best.restaurant_id,
            restaurant_name=best.name,
            near_station=best.near_station,
            avg_cost_est=best.avg_cost_est,
            max_duration_min=best.max_duration_min,
            latest_eta=best.latest_eta,
            suggested_time=None,
            time_delay_min=0,
            commute_over_min=over,
            budget_over_yuan=0,
            tradeoff_text=f"保留 {budget_label}，通勤预期放宽 {over} 分钟",
            large_delay_warning=over > MAX_REASONABLE_DELAY_MIN,
            affected_member_ids=commute_check.affected_member_ids if commute_check else [],
            evaluation=best,
        )

    candidates = [
        ev
        for ev in evaluated
        if _is_non_arrival_ok(ev, ignore_budget=False) and ev.latest_eta is not None
    ]
    if not candidates:
        return None
    best = min(
        candidates,
        key=lambda ev: (
            ev.unverified_must_count,
            ev.latest_eta,
            ev.max_duration_min or 9999,
            ev.avg_cost_est if ev.avg_cost_est is not None else 99999,
        ),
    )
    assert best.latest_eta is not None
    suggested_time = ceil_to_interval(best.latest_eta, ROUNDING_INTERVAL_MIN)
    delay_min = max(0, int((suggested_time - target_time).total_seconds() // 60))
    large_delay = delay_min > MAX_REASONABLE_DELAY_MIN
    tradeoff = f"保留 {budget_label}，晚 {delay_min} 分钟开饭（{suggested_time.strftime('%H:%M')}）"
    if large_delay:
        tradeoff += "（延后较大，建议考虑更换区域）"
    arrival_check = next((c for c in best.checks if c.kind == "arrival_time"), None)
    return ConflictOption(
        option_key="keep_budget",
        title=f"保留 {budget_label}",
        restaurant_id=best.restaurant_id,
        restaurant_name=best.name,
        near_station=best.near_station,
        avg_cost_est=best.avg_cost_est,
        max_duration_min=best.max_duration_min,
        latest_eta=best.latest_eta,
        suggested_time=suggested_time,
        time_delay_min=delay_min,
        budget_over_yuan=0,
        tradeoff_text=tradeoff,
        large_delay_warning=large_delay,
        affected_member_ids=arrival_check.affected_member_ids if arrival_check else [],
        evaluation=best,
    )


def _time_checks_satisfied(ev: RestaurantEval) -> bool:
    arrival = _check_status(ev, "arrival_time")
    commute = _check_status(ev, "commute_limit")
    if arrival is not None and arrival != CheckStatus.SATISFIED:
        return False
    return not (commute is not None and commute != CheckStatus.SATISFIED)


def _build_keep_time_option(
    evaluated: list[RestaurantEval],
    target_time: datetime,
    effective_budget_max: int | None,
    strict_arrival_time: bool = True,
) -> ConflictOption | None:
    if effective_budget_max is None:
        return None
    candidates = [
        ev
        for ev in evaluated
        if _time_checks_satisfied(ev)
        and _is_non_arrival_ok(ev, ignore_budget=True)
        and ev.avg_cost_est is not None
        and ev.avg_cost_est > effective_budget_max
    ]
    if not candidates:
        return None
    best = min(
        candidates,
        key=lambda ev: (
            ev.unverified_must_count,
            (ev.avg_cost_est or 0) - effective_budget_max,
            ev.max_duration_min or 9999,
            ev.total_duration_min or 9999,
        ),
    )
    over = (best.avg_cost_est or 0) - effective_budget_max
    if strict_arrival_time:
        title = f"保留 {target_time.strftime('%H:%M')} 开饭"
        tradeoff = (
            f"保留 {target_time.strftime('%H:%M')} 开饭，"
            f"预计人均 {best.avg_cost_est} 元（预算提高 {over} 元）"
        )
        suggested_time: datetime | None = target_time
    else:
        title = "保留通勤预期时间"
        tradeoff = f"保留通勤预期，预计人均 {best.avg_cost_est} 元（预算提高 {over} 元）"
        suggested_time = None
    return ConflictOption(
        option_key="keep_time",
        title=title,
        restaurant_id=best.restaurant_id,
        restaurant_name=best.name,
        near_station=best.near_station,
        avg_cost_est=best.avg_cost_est,
        max_duration_min=best.max_duration_min,
        latest_eta=best.latest_eta,
        suggested_time=suggested_time,
        time_delay_min=0,
        budget_over_yuan=over,
        tradeoff_text=tradeoff,
        evaluation=best,
    )


def _evaluate_locked(
    engine_input: EngineInput,
    evaluated: list[RestaurantEval],
    effective_budget_max: int | None,
) -> DecisionResult:
    locked = next(
        (ev for ev in evaluated if ev.restaurant_id == engine_input.locked_restaurant_id),
        None,
    )
    if locked is None:
        return DecisionResult(
            outcome_type=OutcomeType.NO_CANDIDATES,
            strategy=engine_input.strategy,
            effective_budget_max=effective_budget_max,
            fallback_suggestions=["未找到锁定的餐厅，请重新选择或添加候选餐厅"],
            explanation="未在当前候选池中找到已锁定的餐厅。",
        )
    if not locked.has_must_violation:
        return DecisionResult(
            outcome_type=OutcomeType.LOCKED_OK,
            strategy=engine_input.strategy,
            effective_budget_max=effective_budget_max,
            recommended=locked,
            ranked_options=[locked],
            explanation=f"已锁定「{locked.name}」，仅更新了各成员预计到达时间，当前安排仍合适。",
        )
    suggested_time = (
        ceil_to_interval(locked.latest_eta, ROUNDING_INTERVAL_MIN)
        if locked.latest_eta is not None
        else None
    )
    conflict_opts: list[ConflictOption] = []
    if suggested_time is not None:
        delay = max(0, int((suggested_time - engine_input.target_time).total_seconds() // 60))
        conflict_opts.append(
            ConflictOption(
                option_key="adjust_locked_time",
                title="保持餐厅并调整开饭时间",
                restaurant_id=locked.restaurant_id,
                restaurant_name=locked.name,
                near_station=locked.near_station,
                avg_cost_est=locked.avg_cost_est,
                max_duration_min=locked.max_duration_min,
                latest_eta=locked.latest_eta,
                suggested_time=suggested_time,
                time_delay_min=delay,
                tradeoff_text=(
                    f"继续在「{locked.name}」，"
                    f"建议改为 {suggested_time.strftime('%H:%M')} 开饭（晚 {delay} 分钟）"
                ),
                large_delay_warning=delay > MAX_REASONABLE_DELAY_MIN,
                evaluation=locked,
            )
        )
    return DecisionResult(
        outcome_type=OutcomeType.LOCKED_WARNING,
        strategy=engine_input.strategy,
        effective_budget_max=effective_budget_max,
        recommended=locked,
        ranked_options=[locked],
        conflict_summary=f"已锁定「{locked.name}」，但当前条件下存在未满足的硬限制。",
        conflict_options=conflict_opts,
        fallback_suggestions=["确认是否按建议时间顺延，或解除锁店后重新比较候选"],
        explanation=f"保持「{locked.name}」不变，已给出更新后的到达时间与调整建议。",
    )


def evaluate_gathering(engine_input: EngineInput) -> DecisionResult:
    """Pure deterministic entry point: evaluate, rank, or solve conflicts without IO."""
    active_members: list[MemberInput] = [
        m for m in engine_input.members if m.status != ParticipantStatus.WITHDRAWN
    ]
    effective_budget_max, budget_owner_ids = compute_effective_budget(active_members)
    route_index: dict[tuple[str, str], RouteInput] = {
        (route.restaurant_id, route.member_id): route for route in engine_input.routes
    }
    evaluated = [
        evaluate_restaurant(
            restaurant=restaurant,
            members=active_members,
            route_index=route_index,
            target_time=engine_input.target_time,
            dining_duration_min=engine_input.dining_duration_min,
            effective_budget_max=effective_budget_max,
            budget_owner_ids=budget_owner_ids,
            privacy_mode=engine_input.privacy_mode,
            preferred_cuisines=engine_input.preferred_cuisines,
            strict_arrival_time=engine_input.strict_arrival_time,
        )
        for restaurant in engine_input.restaurants
    ]

    if engine_input.locked_restaurant_id:
        return _evaluate_locked(engine_input, evaluated, effective_budget_max)

    if not evaluated:
        return DecisionResult(
            outcome_type=OutcomeType.NO_CANDIDATES,
            strategy=engine_input.strategy,
            effective_budget_max=effective_budget_max,
            fallback_suggestions=["扩大搜索商圈半径", "手动添加心仪餐厅进对比盘"],
            explanation="当前没有可供比较的候选餐厅。",
        )

    feasible = [ev for ev in evaluated if not ev.has_must_violation]
    eliminated = [ev for ev in evaluated if ev.has_must_violation]
    if feasible:
        ranked = rank_candidates(feasible, engine_input.strategy, engine_input.prioritize_member_id)
        return DecisionResult(
            outcome_type=OutcomeType.RECOMMENDED,
            strategy=engine_input.strategy,
            effective_budget_max=effective_budget_max,
            recommended=ranked[0],
            backup=ranked[1] if len(ranked) > 1 else None,
            ranked_options=ranked,
            eliminated_options=eliminated,
            explanation=ranked[0].reason_summary,
        )

    keep_budget = _build_keep_budget_option(
        evaluated,
        engine_input.target_time,
        effective_budget_max,
        strict_arrival_time=engine_input.strict_arrival_time,
    )
    keep_time = _build_keep_time_option(
        evaluated,
        engine_input.target_time,
        effective_budget_max,
        strict_arrival_time=engine_input.strict_arrival_time,
    )
    conflict_options = [opt for opt in (keep_budget, keep_time) if opt is not None]
    fallbacks = [
        "让最晚出发或通勤最远的成员改乘打车重新估算",
        "扩大搜索商圈半径或放宽菜系偏好",
        "手动添加心仪的餐厅到候选池对比",
    ]
    if not engine_input.strict_arrival_time:
        if effective_budget_max is not None:
            summary = f"当前预算上限 {effective_budget_max} 元内没有满足全员通勤预期的候选餐厅"
        else:
            summary = "没有候选餐厅能同时满足全员通勤预期与饮食限制"
    elif effective_budget_max is not None:
        summary = (
            f"当前预算上限 {effective_budget_max} 元内"
            f"没有赶得上 {engine_input.target_time.strftime('%H:%M')} 的候选餐厅"
        )
    else:
        summary = (
            "没有候选餐厅能同时满足全部要求"
            f"并在 {engine_input.target_time.strftime('%H:%M')} 前到达"
        )

    return DecisionResult(
        outcome_type=OutcomeType.CONFLICT,
        strategy=engine_input.strategy,
        effective_budget_max=effective_budget_max,
        budget_constraint_note=(
            f"当前预算上限 {effective_budget_max} 元" if effective_budget_max is not None else None
        ),
        eliminated_options=eliminated,
        conflict_summary=summary,
        conflict_options=conflict_options,
        fallback_suggestions=fallbacks,
        explanation="没有完全满足全部条件的方案，请相关成员从以下最小改动中选择。",
    )
