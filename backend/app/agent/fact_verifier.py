import re
from datetime import datetime

from pydantic import BaseModel, Field

from app.engine.types import DecisionResult

_MONEY_RE = re.compile(r"(\d+)\s*元")
_MINUTES_RE = re.compile(r"(\d+)\s*分钟")
_TIME_RE = re.compile(r"\b(\d{1,2}:\d{2})\b")
_CONSULTATION_MARKERS = (
    "行吗",
    "可以吗",
    "合适吗",
    "方便吗",
    "怎么样",
    "看行不行",
    "同意吗",
    "意见吗",
    "吗？",
    "吗?",
)


class VerificationResult(BaseModel):
    passed: bool
    violations: list[str] = Field(default_factory=list)


def _normalize_hhmm(raw: str) -> str:
    hh, mm = raw.split(":", 1)
    return f"{int(hh):02d}:{int(mm):02d}"


def build_fact_allowlist(
    decision: DecisionResult,
    target_time: datetime | None = None,
) -> tuple[set[int], set[int], set[str]]:
    money: set[int] = set()
    minutes: set[int] = set()
    times: set[str] = set()

    if target_time is not None:
        times.add(target_time.strftime("%H:%M"))
    if decision.effective_budget_max is not None:
        money.add(decision.effective_budget_max)

    def collect_eval(ev) -> None:  # type: ignore[no-untyped-def]
        if ev is None:
            return
        if ev.avg_cost_est is not None:
            money.add(ev.avg_cost_est)
        if ev.max_duration_min is not None:
            minutes.add(ev.max_duration_min)
        if ev.total_duration_min is not None:
            minutes.add(ev.total_duration_min)
        if ev.latest_eta is not None:
            times.add(ev.latest_eta.strftime("%H:%M"))
        for mr in ev.member_routes:
            if mr.duration_min is not None:
                minutes.add(mr.duration_min)
            if mr.late_by_min:
                minutes.add(mr.late_by_min)
            if mr.eta is not None:
                times.add(mr.eta.strftime("%H:%M"))
        for check in ev.checks:
            if check.delta is not None:
                if check.kind == "budget":
                    money.add(check.delta)
                else:
                    minutes.add(check.delta)

    collect_eval(decision.recommended)
    collect_eval(decision.backup)
    for item in decision.ranked_options:
        collect_eval(item)
    for item in decision.eliminated_options:
        collect_eval(item)
    for opt in decision.conflict_options:
        if opt.avg_cost_est is not None:
            money.add(opt.avg_cost_est)
        if opt.budget_over_yuan:
            money.add(opt.budget_over_yuan)
        if opt.max_duration_min is not None:
            minutes.add(opt.max_duration_min)
        if opt.time_delay_min:
            minutes.add(opt.time_delay_min)
        if opt.latest_eta is not None:
            times.add(opt.latest_eta.strftime("%H:%M"))
        if opt.suggested_time is not None:
            times.add(opt.suggested_time.strftime("%H:%M"))
        collect_eval(opt.evaluation)

    return money, minutes, times


class FactVerifier:
    """Rejects LLM-polished text containing ungrounded numbers or missing consultation phrasing."""

    def verify(
        self,
        text: str,
        decision: DecisionResult,
        *,
        target_time: datetime | None = None,
        require_consultation: bool = True,
    ) -> VerificationResult:
        allowed_money, allowed_minutes, allowed_times = build_fact_allowlist(decision, target_time)
        violations: list[str] = []

        for match in _MONEY_RE.findall(text):
            amount = int(match)
            if amount not in allowed_money:
                violations.append(f"未经引擎确认的金额：{amount} 元")

        for match in _MINUTES_RE.findall(text):
            mins = int(match)
            if mins not in allowed_minutes:
                violations.append(f"未经引擎确认的分钟数：{mins} 分钟")

        for match in _TIME_RE.findall(text):
            hhmm = _normalize_hhmm(match)
            if hhmm not in allowed_times:
                violations.append(f"未经引擎确认的时刻：{hhmm}")

        if require_consultation and not any(
            marker in text[-20:] for marker in _CONSULTATION_MARKERS
        ):
            violations.append("群消息缺少征询参与者同意的结尾句式")

        return VerificationResult(passed=not violations, violations=violations)
