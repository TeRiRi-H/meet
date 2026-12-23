from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.engine.types import ConstraintLevel, SortStrategy, TravelMode


class GatheringPatch(BaseModel):
    target_time: datetime | None = None
    cuisine_keywords: list[str] | None = None
    strategy: SortStrategy | None = None
    prioritize_member_ref: str | None = None
    locked_restaurant_id: str | None = None
    unlock_restaurant: bool = False


class ParticipantPatch(BaseModel):
    participant_ref: str
    earliest_departure_at: datetime | None = None
    travel_mode: TravelMode | None = None
    origin_query: str | None = None
    budget_max: int | None = None
    budget_level: ConstraintLevel | None = None
    dietary_add: list[str] = Field(default_factory=list)
    status: Literal["ready", "withdrawn"] | None = None


class StatePatch(BaseModel):
    intent: Literal[
        "create_gathering",
        "update_constraints",
        "lock_restaurant",
        "switch_strategy",
        "clarify",
    ] = "update_constraints"
    summary_for_user: str = ""
    gathering_patch: GatheringPatch = Field(default_factory=GatheringPatch)
    participant_patches: list[ParticipantPatch] = Field(default_factory=list)
    clarification_needed: list[str] = Field(default_factory=list)


class ChatPatchOutcome(BaseModel):
    used_llm: bool
    fallback_to_form: bool = False
    message: str = ""
    patch: StatePatch | None = None
