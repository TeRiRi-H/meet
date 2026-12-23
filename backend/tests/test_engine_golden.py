import time
from datetime import datetime

from app.engine.conflict_resolver import evaluate_gathering
from app.engine.demo_data import CST, build_demo_engine_input
from app.engine.types import (
    CheckStatus,
    ConstraintLevel,
    MemberInput,
    OutcomeType,
    ParticipantStatus,
    RestaurantInput,
    SortStrategy,
)


def test_demo_stage1_minimax_recommends_alley() -> None:
    inp = build_demo_engine_input(azhe_delayed=False, xiaoman_budget_cap=False)
    start = time.perf_counter()
    res = evaluate_gathering(inp)
    elapsed_ms = (time.perf_counter() - start) * 1000

    assert elapsed_ms < 5.0
    assert res.outcome_type == OutcomeType.RECOMMENDED
    assert res.recommended is not None
    assert res.recommended.name == "巷里小馆"
    assert res.recommended.avg_cost_est == 92
    assert res.recommended.max_duration_min == 29
    assert res.recommended.total_duration_min == 81
    assert "合计多花 6 分钟" in res.recommended.reason_summary
    assert "阿哲少走 21 分钟" in res.recommended.reason_summary

    by_name = {item.name: item for item in res.ranked_options}
    assert by_name["老地方"].total_duration_min == 75
    assert by_name["老地方"].max_duration_min == 50
    assert by_name["青禾砂锅"].total_duration_min == 83
    assert by_name["青禾砂锅"].max_duration_min == 34
    assert by_name["松风小厨"].total_duration_min == 76
    assert by_name["松风小厨"].max_duration_min == 36
    assert res.backup is not None and res.backup.name == "青禾砂锅"


def test_demo_stage2_azhe_delayed_switches_to_songfeng() -> None:
    inp = build_demo_engine_input(azhe_delayed=True, xiaoman_budget_cap=False)
    res = evaluate_gathering(inp)

    assert res.outcome_type == OutcomeType.RECOMMENDED
    assert res.recommended is not None
    assert res.recommended.name == "松风小厨"
    azhe_sf = next(mr for mr in res.recommended.member_routes if mr.member_id == "m_azhe")
    assert azhe_sf.eta == datetime(2026, 12, 25, 18, 55, tzinfo=CST)

    alley_elim = next(ev for ev in res.eliminated_options if ev.name == "巷里小馆")
    azhe_alley = next(mr for mr in alley_elim.member_routes if mr.member_id == "m_azhe")
    assert azhe_alley.eta == datetime(2026, 12, 25, 19, 9, tzinfo=CST)
    assert azhe_alley.late_by_min == 9


def test_demo_stage3_budget_conflict_two_options_and_privacy_masking() -> None:
    inp = build_demo_engine_input(azhe_delayed=True, xiaoman_budget_cap=True, privacy_mode=True)
    res = evaluate_gathering(inp)

    assert res.outcome_type == OutcomeType.CONFLICT
    assert res.conflict_summary is not None
    assert "当前预算上限 80 元" in res.conflict_summary
    assert "小满" not in res.conflict_summary

    opts = {opt.option_key: opt for opt in res.conflict_options}
    assert set(opts.keys()) == {"keep_budget", "keep_time"}

    keep_budget = opts["keep_budget"]
    assert keep_budget.restaurant_name == "青禾砂锅"
    assert keep_budget.avg_cost_est == 72
    assert keep_budget.latest_eta == datetime(2026, 12, 25, 19, 4, tzinfo=CST)
    assert keep_budget.suggested_time == datetime(2026, 12, 25, 19, 5, tzinfo=CST)
    assert keep_budget.time_delay_min == 5

    keep_time = opts["keep_time"]
    assert keep_time.restaurant_name == "松风小厨"
    assert keep_time.avg_cost_est == 96
    assert keep_time.budget_over_yuan == 16
    assert keep_time.latest_eta == datetime(2026, 12, 25, 18, 55, tzinfo=CST)
    assert keep_time.suggested_time == datetime(2026, 12, 25, 19, 0, tzinfo=CST)


def test_strategy_switching_and_locked_restaurant_mode() -> None:
    min_total = evaluate_gathering(build_demo_engine_input(strategy=SortStrategy.MIN_TOTAL))
    assert min_total.recommended is not None
    assert min_total.recommended.name == "老地方"

    prio_azhe = evaluate_gathering(
        build_demo_engine_input(
            strategy=SortStrategy.PRIORITIZE_MEMBER,
            prioritize_member_id="m_azhe",
        )
    )
    assert prio_azhe.recommended is not None
    assert prio_azhe.recommended.name == "松风小厨"

    locked = evaluate_gathering(
        build_demo_engine_input(azhe_delayed=True, locked_restaurant_id="rest_alley")
    )
    assert locked.outcome_type == OutcomeType.LOCKED_WARNING
    assert locked.recommended is not None
    assert locked.recommended.name == "巷里小馆"
    assert locked.conflict_options[0].suggested_time == datetime(2026, 12, 25, 19, 10, tzinfo=CST)


def test_unverified_fields_are_demoted_and_withdrawn_member_ignored() -> None:
    inp = build_demo_engine_input()
    restaurants = [
        RestaurantInput(
            id="rest_unknown",
            name="神秘小馆",
            avg_cost_est=None,
            open_hours_raw=None,
            tags=[],
            cuisine="",
        )
        if r.id == "rest_old_place"
        else r
        for r in inp.restaurants
    ]
    members = [
        MemberInput(
            id="m_xiaoman",
            display_name="小满",
            earliest_departure_at=datetime(2026, 12, 25, 18, 15, tzinfo=CST),
            budget_max=100,
            budget_level=ConstraintLevel.MUST,
        )
        if m.id == "m_xiaoman"
        else m
        for m in inp.members
    ]
    res = evaluate_gathering(
        inp.model_copy(update={"restaurants": restaurants, "members": members})
    )
    unknown = next(ev for ev in res.ranked_options if ev.restaurant_id == "rest_unknown")
    assert unknown.unverified_must_count >= 2
    assert any(c.kind == "budget" and c.status == CheckStatus.UNVERIFIED for c in unknown.checks)
    assert res.ranked_options[-1].restaurant_id == "rest_unknown"

    withdrawn_inp = build_demo_engine_input(azhe_delayed=True, xiaoman_budget_cap=True)
    updated_members = [
        m.model_copy(update={"status": ParticipantStatus.WITHDRAWN}) if m.id == "m_azhe" else m
        for m in withdrawn_inp.members
    ]
    res_after_withdraw = evaluate_gathering(
        withdrawn_inp.model_copy(update={"members": updated_members})
    )
    assert res_after_withdraw.outcome_type == OutcomeType.RECOMMENDED
    assert res_after_withdraw.recommended is not None
    # With 阿哲 withdrawn, 老地方 has max duration 17 min (我 8 / 小满 17) vs 青禾砂锅 34 min.
    assert res_after_withdraw.recommended.name == "老地方"
    assert res_after_withdraw.recommended.max_duration_min == 17
