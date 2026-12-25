from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.engine.types import ConstraintLevel, DecisionResult, TravelMode


class PublicGatheringSummary(BaseModel):
    """Zero-PII view used by invite landing pages and SSR Open Graph previews."""

    share_code: str
    title: str
    city: str
    mode: str
    status: str
    target_time: datetime
    dining_duration_min: int
    cuisine_keywords: list[str] = Field(default_factory=list)
    invite_enabled: bool
    participants_count: int
    ready_count: int
    max_duration_min: int | None = None
    confirmed_restaurant_name: str | None = None
    confirmed_restaurant_address: str | None = None
    confirmed_time: datetime | None = None


class CollabMemberSummary(BaseModel):
    """Group-visible member info: duration & ETA transparent, origin & budget strictly hidden."""

    id: str
    display_name: str
    role: str
    status: str
    duration_min: int | None = None
    eta: datetime | None = None
    late_by_min: int = 0
    has_late_risk: bool = False


class ActivityLogEntry(BaseModel):
    id: str
    at: str
    actor_label: str
    action: str
    summary: str
    privacy_redacted: bool = False


class MyParticipantProfile(BaseModel):
    """Private fields returned exclusively to the owning participant."""

    id: str
    display_name: str
    role: str
    status: str
    origin_label: str | None = None
    earliest_departure_at: datetime
    travel_mode: TravelMode
    budget_max: int | None = None
    budget_level: ConstraintLevel
    dietary_tags: list[str] = Field(default_factory=list)
    dietary_level: ConstraintLevel
    preferred_cuisines: list[str] = Field(default_factory=list)
    max_commute_min: int | None = None
    row_version: int = 1
    private_note: str | None = None
    navigation_links: dict[str, str] = Field(default_factory=dict)


class VoteCountSummary(BaseModel):
    option_key: str
    approve: int = 0
    acceptable: int = 0
    reject: int = 0
    is_stale: bool = False
    my_stance: str | None = None


class CollabGatheringView(BaseModel):
    """Strict privacy-projected view shared by collab participants and collab hosts."""

    id: str
    share_code: str
    title: str
    mode: str
    status: str
    is_demo: bool
    city: str
    revision: int
    is_stale: bool
    target_time: datetime
    strict_arrival_time: bool = True
    dining_duration_min: int
    cuisine_keywords: list[str] = Field(default_factory=list)
    strategy: str
    locked_restaurant_id: str | None = None
    confirmed_restaurant_id: str | None = None
    confirmed_time: datetime | None = None
    confirmed_message: str | None = None
    final_notice_draft: str | None = None
    invite_enabled: bool
    viewer_role: Literal["host", "participant"]
    participants_summary: list[CollabMemberSummary] = Field(default_factory=list)
    my_profile: MyParticipantProfile | None = None
    decision: DecisionResult | None = None
    votes_summary: list[VoteCountSummary] = Field(default_factory=list)
    recent_changes: list[ActivityLogEntry] = Field(default_factory=list)
    navigation_links: dict[str, str] = Field(default_factory=dict)
    estimate_disclaimer: str = (
        "预计人均与预计到达时间均为估算值，不保证实际消费、准点到达或到店有座。"
    )


class InviteToggleRequest(BaseModel):
    action: Literal["enable", "disable", "reset"]


class JoinParticipantRequest(BaseModel):
    invite_token: str = Field(min_length=8)
    expected_revision: int | None = Field(default=None, ge=1)
    display_name: str = Field(min_length=1, max_length=64)
    origin_label: str = Field(min_length=1, max_length=120)
    origin_lng: float = Field(ge=-180.0, le=180.0)
    origin_lat: float = Field(ge=-90.0, le=90.0)
    hub_id: str | None = None
    earliest_departure_at: datetime | None = None
    travel_mode: TravelMode = TravelMode.TRANSIT
    budget_max: int | None = Field(default=None, ge=1, le=100000)
    budget_level: ConstraintLevel = ConstraintLevel.ANY
    dietary_tags: list[str] = Field(default_factory=list)
    dietary_level: ConstraintLevel = ConstraintLevel.MUST
    preferred_cuisines: list[str] = Field(default_factory=list)
    max_commute_min: int | None = Field(default=None, ge=1, le=300)
    private_note: str | None = Field(default=None, max_length=300)


class UpdateMeRequest(BaseModel):
    expected_revision: int | None = Field(default=None, ge=1)
    expected_participant_version: int | None = Field(default=None, ge=1)
    display_name: str | None = Field(default=None, min_length=1, max_length=64)
    origin_label: str | None = Field(default=None, min_length=1, max_length=120)
    origin_lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    origin_lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    hub_id: str | None = None
    earliest_departure_at: datetime | None = None
    late_by_minutes: int | None = Field(default=None, ge=1, le=240)
    travel_mode: TravelMode | None = None
    budget_max: int | None = Field(default=None, ge=1, le=100000)
    budget_level: ConstraintLevel | None = None
    dietary_tags: list[str] | None = None
    dietary_level: ConstraintLevel | None = None
    preferred_cuisines: list[str] | None = None
    max_commute_min: int | None = Field(default=None, ge=1, le=300)
    clear_max_commute: bool = False
    private_note: str | None = Field(default=None, max_length=300)
    status: Literal["ready", "withdrawn"] | None = None
    withdraw_reason: str | None = Field(default=None, max_length=200)


class VoteRequest(BaseModel):
    expected_revision: int | None = Field(default=None, ge=1)
    option_key: str = Field(min_length=1, max_length=64)
    stance: Literal["approve", "acceptable", "reject"]
    note: str | None = Field(default=None, max_length=200)


def scrub_decision_for_collab(decision: DecisionResult) -> DecisionResult:
    """Ensure conflict metadata never leaks who owns the lowest budget cap."""
    data: dict[str, Any] = decision.model_dump(mode="python")
    for key in ("ranked_options", "eliminated_options"):
        for item in data.get(key, []):
            for check in item.get("checks", []):
                if check.get("kind") == "budget":
                    check["affected_member_ids"] = []
    for slot in ("recommended", "backup"):
        item = data.get(slot)
        if item:
            for check in item.get("checks", []):
                if check.get("kind") == "budget":
                    check["affected_member_ids"] = []
    return DecisionResult.model_validate(data)
