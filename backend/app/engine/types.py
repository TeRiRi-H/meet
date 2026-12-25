from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class ConstraintLevel(StrEnum):
    MUST = "must"
    PREFER = "prefer"
    ANY = "any"


class CheckStatus(StrEnum):
    SATISFIED = "satisfied"
    VIOLATED = "violated"
    UNVERIFIED = "unverified"


class SortStrategy(StrEnum):
    MINIMAX = "minimax"
    MIN_TOTAL = "min_total"
    PRIORITIZE_MEMBER = "prioritize_member"


class TravelMode(StrEnum):
    TRANSIT = "transit"
    DRIVING = "driving"
    WALKING = "walking"
    BICYCLING = "bicycling"


class ParticipantStatus(StrEnum):
    ACTIVE = "active"
    WITHDRAWN = "withdrawn"


class OutcomeType(StrEnum):
    RECOMMENDED = "recommended"
    CONFLICT = "conflict"
    LOCKED_OK = "locked_ok"
    LOCKED_WARNING = "locked_warning"
    NO_CANDIDATES = "no_candidates"


class MemberInput(BaseModel):
    id: str
    display_name: str
    earliest_departure_at: datetime
    travel_mode: TravelMode = TravelMode.TRANSIT
    budget_max: int | None = None
    budget_level: ConstraintLevel = ConstraintLevel.ANY
    dietary_restrictions: list[str] = Field(default_factory=list)
    dietary_level: ConstraintLevel = ConstraintLevel.MUST
    preferred_cuisines: list[str] = Field(default_factory=list)
    max_commute_min: int | None = Field(default=None, ge=5, le=300)
    status: ParticipantStatus = ParticipantStatus.ACTIVE


class OpenWindow(BaseModel):
    start_minute: int = Field(ge=0, le=1440)
    end_minute: int = Field(ge=0, le=2880)


class RestaurantInput(BaseModel):
    id: str
    name: str
    address: str = ""
    near_station: str = ""
    avg_cost_est: int | None = None
    cost_source: str = "amap"
    open_hours_raw: str | None = None
    open_windows: list[OpenWindow] | None = None
    open_hours_source: str = "amap"
    tags: list[str] = Field(default_factory=list)
    cuisine: str = ""
    metro_distance_m: int | None = None
    rating: float | None = None
    source: str = "amap"


class RouteInput(BaseModel):
    restaurant_id: str
    member_id: str
    duration_min: int | None = None
    walk_distance_m: int | None = None
    transit_cost_yuan: float | None = None
    mode: TravelMode = TravelMode.TRANSIT
    source: str = "amap"


class EngineInput(BaseModel):
    target_time: datetime
    dining_duration_min: int = 90
    strict_arrival_time: bool = True
    strategy: SortStrategy = SortStrategy.MINIMAX
    prioritize_member_id: str | None = None
    locked_restaurant_id: str | None = None
    privacy_mode: bool = False
    members: list[MemberInput]
    restaurants: list[RestaurantInput]
    routes: list[RouteInput]
    preferred_cuisines: list[str] = Field(default_factory=list)


class ConstraintCheck(BaseModel):
    kind: str
    level: ConstraintLevel
    status: CheckStatus
    message: str
    delta: int | None = None
    affected_member_ids: list[str] = Field(default_factory=list)
    missing_field: str | None = None
    hint: str | None = None


class MemberRouteEval(BaseModel):
    member_id: str
    display_name: str
    duration_min: int | None
    eta: datetime | None
    late_by_min: int = 0
    commute_over_min: int = 0
    max_commute_min: int | None = None
    walk_distance_m: int | None = None
    mode: TravelMode
    is_estimate: bool = True


class RestaurantEval(BaseModel):
    restaurant_id: str
    name: str
    address: str
    near_station: str
    avg_cost_est: int | None
    cost_source: str
    open_hours_raw: str | None
    metro_distance_m: int | None
    source: str
    member_routes: list[MemberRouteEval]
    max_duration_min: int | None
    total_duration_min: int | None
    latest_eta: datetime | None
    checks: list[ConstraintCheck]
    has_must_violation: bool
    unverified_must_count: int
    prefer_score: int
    matched_cuisines: list[str] = Field(default_factory=list)
    cuisine_match_count: int = 0
    is_estimate: bool = True
    reason_summary: str = ""
    delta_vs_baseline: str | None = None


class ConflictOption(BaseModel):
    option_key: str
    title: str
    restaurant_id: str
    restaurant_name: str
    near_station: str
    avg_cost_est: int | None
    max_duration_min: int | None
    latest_eta: datetime | None
    suggested_time: datetime | None
    time_delay_min: int = 0
    commute_over_min: int = 0
    budget_over_yuan: int = 0
    tradeoff_text: str
    large_delay_warning: bool = False
    affected_member_ids: list[str] = Field(default_factory=list)
    evaluation: RestaurantEval


class DecisionResult(BaseModel):
    outcome_type: OutcomeType
    strategy: SortStrategy
    effective_budget_max: int | None
    budget_constraint_note: str | None = None
    recommended: RestaurantEval | None = None
    backup: RestaurantEval | None = None
    ranked_options: list[RestaurantEval] = Field(default_factory=list)
    eliminated_options: list[RestaurantEval] = Field(default_factory=list)
    conflict_summary: str | None = None
    conflict_options: list[ConflictOption] = Field(default_factory=list)
    fallback_suggestions: list[str] = Field(default_factory=list)
    explanation: str = ""


class WeatherInput(BaseModel):
    condition_text: str
    temperature_c: float | None = None
    wind_level: int | None = None


class WeatherMemberImpact(BaseModel):
    member_id: str
    display_name: str
    current_mode: TravelMode
    walk_distance_m: int | None
    reason: str


class WeatherImpactResult(BaseModel):
    is_severe: bool
    severity_reasons: list[str] = Field(default_factory=list)
    impacted: bool
    impacted_members: list[WeatherMemberImpact] = Field(default_factory=list)
    shelter_restaurant_ids: list[str] = Field(default_factory=list)
    advice: str = ""
