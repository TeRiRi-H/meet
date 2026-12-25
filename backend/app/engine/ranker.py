from math import inf

from app.engine.types import RestaurantEval, SortStrategy


def sort_key(
    ev: RestaurantEval,
    strategy: SortStrategy,
    prioritize_member_id: str | None = None,
) -> tuple[float, ...]:
    max_dur = float(ev.max_duration_min) if ev.max_duration_min is not None else inf
    total_dur = float(ev.total_duration_min) if ev.total_duration_min is not None else inf
    cost = float(ev.avg_cost_est) if ev.avg_cost_est is not None else inf
    unverified = float(ev.unverified_must_count)
    # Mild bounded bonus only when members explicitly stated personal "want to eat" cuisines.
    bonus = float(min(ev.cuisine_match_count * 4, 12)) if ev.cuisine_match_count > 0 else 0.0
    eff_max = max(0.0, max_dur - bonus) if max_dur != inf else inf
    eff_total = max(0.0, total_dur - bonus) if total_dur != inf else inf

    if strategy == SortStrategy.MIN_TOTAL:
        return (unverified, eff_total, eff_max, cost, -float(ev.prefer_score))

    if strategy == SortStrategy.PRIORITIZE_MEMBER and prioritize_member_id:
        target = next(
            (item for item in ev.member_routes if item.member_id == prioritize_member_id),
            None,
        )
        member_dur = (
            float(target.duration_min) if target and target.duration_min is not None else inf
        )
        eff_member = max(0.0, member_dur - bonus) if member_dur != inf else inf
        return (unverified, eff_member, eff_max, eff_total, cost, -float(ev.prefer_score))

    return (unverified, eff_max, eff_total, cost, -float(ev.prefer_score))


def rank_candidates(
    feasible: list[RestaurantEval],
    strategy: SortStrategy,
    prioritize_member_id: str | None = None,
) -> list[RestaurantEval]:
    ranked = sorted(feasible, key=lambda item: sort_key(item, strategy, prioritize_member_id))
    if not ranked:
        return ranked
    return _annotate_reasons(ranked, strategy, prioritize_member_id)


def _annotate_reasons(
    ranked: list[RestaurantEval],
    strategy: SortStrategy,
    prioritize_member_id: str | None,
) -> list[RestaurantEval]:
    min_total_item = min(
        (item for item in ranked if item.total_duration_min is not None),
        key=lambda item: item.total_duration_min or 0,
        default=None,
    )
    output: list[RestaurantEval] = []
    for item in ranked:
        delta_text = _build_delta_vs_min_total(item, min_total_item)
        summary = _build_summary(item, strategy, prioritize_member_id, delta_text)
        output.append(
            item.model_copy(update={"reason_summary": summary, "delta_vs_baseline": delta_text})
        )
    return output


def _build_delta_vs_min_total(
    item: RestaurantEval,
    baseline: RestaurantEval | None,
) -> str | None:
    if (
        baseline is None
        or baseline.restaurant_id == item.restaurant_id
        or item.total_duration_min is None
        or baseline.total_duration_min is None
        or item.max_duration_min is None
        or baseline.max_duration_min is None
    ):
        return None
    total_diff = item.total_duration_min - baseline.total_duration_min
    saved_max = baseline.max_duration_min - item.max_duration_min
    if saved_max <= 0:
        return None
    farthest_baseline = max(
        (mr for mr in baseline.member_routes if mr.duration_min is not None),
        key=lambda mr: mr.duration_min or 0,
        default=None,
    )
    who = farthest_baseline.display_name if farthest_baseline else "最远的成员"
    if total_diff >= 0:
        return f"相对「{baseline.name}」三人合计多花 {total_diff} 分钟，{who}少走 {saved_max} 分钟"
    return f"相对「{baseline.name}」合计少花 {-total_diff} 分钟，{who}少走 {saved_max} 分钟"


def _build_summary(
    item: RestaurantEval,
    strategy: SortStrategy,
    prioritize_member_id: str | None,
    delta_text: str | None,
) -> str:
    parts: list[str] = []
    if item.max_duration_min is not None:
        if strategy == SortStrategy.MIN_TOTAL and item.total_duration_min is not None:
            parts.append(
                f"大家合计 {item.total_duration_min} 分钟，最长 {item.max_duration_min} 分钟"
            )
        elif strategy == SortStrategy.PRIORITIZE_MEMBER and prioritize_member_id:
            target = next(
                (mr for mr in item.member_routes if mr.member_id == prioritize_member_id),
                None,
            )
            if target and target.duration_min is not None:
                parts.append(f"优先照顾{target.display_name}（约 {target.duration_min} 分钟）")
        else:
            parts.append(f"最长路程 {item.max_duration_min} 分钟")
    if delta_text:
        parts.append(delta_text)
    if item.matched_cuisines:
        parts.append(f"命中想吃：{'、'.join(item.matched_cuisines[:3])}")
    if item.unverified_must_count > 0:
        parts.append(f"有 {item.unverified_must_count} 项信息待确认")
    return "；".join(parts)
