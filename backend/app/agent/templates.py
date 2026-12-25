from datetime import datetime

from app.engine.types import DecisionResult

_WEEKDAY_ZH = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")


def format_weekday_label(target_time: datetime) -> str:
    return _WEEKDAY_ZH[target_time.weekday()]


def render_group_message(
    decision: DecisionResult,
    *,
    target_time: datetime,
    selected_option_key: str | None = None,
    weekday_label: str | None = None,
    weather_tip: str | None = None,
) -> str:
    day = weekday_label or format_weekday_label(target_time)
    prefix_weather = f"{weather_tip.rstrip('。！')}。" if weather_tip else ""

    if selected_option_key and decision.conflict_options:
        chosen = next(
            (opt for opt in decision.conflict_options if opt.option_key == selected_option_key),
            None,
        )
        if chosen is not None:
            loc = (
                f"{chosen.near_station}附近的{chosen.restaurant_name}"
                if chosen.near_station
                else chosen.restaurant_name
            )
            cost_part = (
                f"人均大约 {chosen.avg_cost_est} 元"
                if chosen.avg_cost_est is not None
                else "人均待确认"
            )
            dist_part = (
                f"最远的路程 {chosen.max_duration_min} 分钟"
                if chosen.max_duration_min is not None
                else "路程时间待确认"
            )
            if chosen.time_delay_min > 0 and chosen.suggested_time is not None:
                time_part = (
                    f"咱们晚 {chosen.time_delay_min} 分钟，"
                    f"{chosen.suggested_time.strftime('%H:%M')} 见"
                )
            elif chosen.budget_over_yuan > 0:
                time_part = (
                    f"{target_time.strftime('%H:%M')} 见（预算需提高 {chosen.budget_over_yuan} 元）"
                )
            else:
                meet_time = (chosen.suggested_time or target_time).strftime("%H:%M")
                time_part = f"{meet_time} 见"
            return (
                f"{day}咱们约在{loc}吧！{cost_part}，{dist_part}。"
                f"{prefix_weather}{time_part}，大家看行吗？"
            )

    rec = decision.recommended
    if rec is None:
        return (
            f"{day}原定 {target_time.strftime('%H:%M')} 的聚餐暂时还没找到完全合适的店，"
            f"{prefix_weather}要不要一起看看备选商圈或微调下时间预算，大家看行吗？"
        )

    loc = f"{rec.near_station}附近的{rec.name}" if rec.near_station else rec.name
    cost_part = f"人均大约 {rec.avg_cost_est} 元" if rec.avg_cost_est is not None else "人均待确认"
    dist_part = (
        f"最远的路程 {rec.max_duration_min} 分钟"
        if rec.max_duration_min is not None
        else "路程时间待确认"
    )
    return (
        f"{day}咱们约在{loc}吧！{cost_part}，{dist_part}。"
        f"{prefix_weather}{target_time.strftime('%H:%M')} 见，大家看行吗？"
    )


def render_final_notice(
    *,
    target_time: datetime,
    restaurant_name: str,
    near_station: str = "",
    avg_cost_est: int | None = None,
    max_duration_min: int | None = None,
    approved_count: int = 0,
    total_members: int = 0,
    nav_url: str | None = None,
    weather_tip: str | None = None,
    weekday_label: str | None = None,
) -> str:
    """Deterministic zero-PII closing notice for WeChat groups after voting/confirmation."""
    day = weekday_label or format_weekday_label(target_time)
    loc = f"{near_station}附近的「{restaurant_name}」" if near_station else f"「{restaurant_name}」"
    lines = [
        f"【定案通知】{day} {target_time.strftime('%H:%M')} 在{loc}碰面！",
    ]
    cost_note = (
        f"预计人均约 {avg_cost_est} 元" if avg_cost_est is not None else "人均待到店确认"
    )
    details: list[str] = [cost_note]
    if max_duration_min is not None:
        details.append(f"最远路程约 {max_duration_min} 分钟")
    if approved_count > 0 and total_members > 0:
        details.append(f"已确认可行 {approved_count}/{total_members} 人")
    elif approved_count > 0:
        details.append(f"已有 {approved_count} 人确认可行")
    lines.append(" · ".join(details))
    if weather_tip:
        lines.append(f"天气提醒：{weather_tip.rstrip('。！')}。")
    if nav_url:
        lines.append(f"直达导航：{nav_url}")
    lines.append("也可从页面导出 .ics 日历提醒（不含任何个人出发地或预算）。")
    return "\n".join(lines)
