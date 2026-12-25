from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.engine.types import (
    ConstraintLevel,
    DecisionResult,
    SortStrategy,
    TravelMode,
)


class OriginInput(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    lng: float = Field(ge=-180.0, le=180.0)
    lat: float = Field(ge=-90.0, le=90.0)
    hub_id: str | None = None
    city_code: str | None = Field(default=None, max_length=16)
    adcode: str | None = Field(default=None, max_length=16)


class CreateParticipantInput(BaseModel):
    display_name: str = Field(min_length=1, max_length=64)
    role: Literal["host", "member"] = "member"
    origin: OriginInput
    earliest_departure_at: datetime | None = None
    travel_mode: TravelMode = TravelMode.TRANSIT
    budget_max: int | None = Field(default=None, ge=1, le=100000)
    budget_level: ConstraintLevel = ConstraintLevel.ANY
    dietary_tags: list[str] = Field(default_factory=list)
    dietary_level: ConstraintLevel = ConstraintLevel.MUST
    preferred_cuisines: list[str] = Field(default_factory=list)
    max_commute_min: int | None = Field(default=None, ge=1, le=300)
    private_note: str | None = Field(default=None, max_length=300)


class CreateGatheringRequest(BaseModel):
    title: str = Field(default="周末约饭", min_length=1, max_length=120)
    mode: Literal["solo", "collab"] = "solo"
    city: str = Field(default="beijing", min_length=1, max_length=32)
    target_time: datetime | None = None
    strict_arrival_time: bool | None = None
    dining_duration_min: int = Field(default=90, ge=30, le=300)
    cuisine_keywords: list[str] = Field(default_factory=list)
    strategy: SortStrategy = SortStrategy.MINIMAX
    participants: list[CreateParticipantInput] = Field(min_length=1, max_length=20)
    is_demo: bool = False


class RecomputeRequest(BaseModel):
    expected_revision: int | None = Field(default=None, ge=1)
    expected_fields: dict[str, Any] | None = None
    strategy: SortStrategy | None = None
    prioritize_member_id: str | None = None
    locked_restaurant_id: str | None = None
    unlock_restaurant: bool = False
    target_time: datetime | None = None
    strict_arrival_time: bool | None = None
    cuisine_keywords: list[str] | None = None


class ChatUpdateRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    expected_revision: int | None = Field(default=None, ge=1)


class ManualRestaurantRequest(BaseModel):
    expected_revision: int | None = Field(default=None, ge=1)
    restaurant_id: str | None = None
    search_by_name: str | None = Field(default=None, max_length=120)
    name: str | None = Field(default=None, max_length=120)
    address: str = ""
    near_station: str = ""
    coord_lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    coord_lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    avg_cost_est: int | None = Field(default=None, ge=1, le=10000)
    open_hours_raw: str | None = Field(default=None, max_length=200)
    cuisine: str = ""
    tags: list[str] = Field(default_factory=list)
    metro_distance_m: int | None = Field(default=None, ge=0, le=10000)


class ConfirmGatheringRequest(BaseModel):
    restaurant_id: str
    confirmed_time: datetime | None = None
    selected_option_key: str | None = None
    message_override: str | None = Field(default=None, max_length=1000)


class DemoStepRequest(BaseModel):
    azhe_delayed: bool = False
    xiaoman_budget_cap: bool = False
    strategy: SortStrategy = SortStrategy.MINIMAX
    prioritize_member_id: str | None = None
    locked_restaurant_id: str | None = None
    selected_option_key: str | None = None
    privacy_mode: bool = False


class ParseTextRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class BatchImportItem(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    area_hint: str | None = Field(default=None, max_length=120)
    avg_cost_hint: int | None = Field(default=None, ge=1, le=10000)
    coord_lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    coord_lat: float | None = Field(default=None, ge=-90.0, le=90.0)


class BatchImportRequest(BaseModel):
    expected_revision: int | None = Field(default=None, ge=1)
    items: list[BatchImportItem] = Field(min_length=1, max_length=5)


class DemoImportTextRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    azhe_delayed: bool = False
    xiaoman_budget_cap: bool = False
    strategy: SortStrategy = SortStrategy.MINIMAX
    prioritize_member_id: str | None = None
    locked_restaurant_id: str | None = None
    selected_option_key: str | None = None
    privacy_mode: bool = False


class DemoResponse(BaseModel):
    is_demo: bool = True
    disclaimer: str = "模拟演示数据：店名、位置、人均与路线用时均为虚构示例"
    target_time: datetime
    azhe_delayed: bool
    xiaoman_budget_cap: bool
    decision: DecisionResult
    group_message: str
    final_notice: str = ""
    navigation_links: dict[str, str]
    imported_names: list[str] = Field(default_factory=list)
