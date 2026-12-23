import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JSONType, utcnow


class CandidateRestaurant(Base):
    __tablename__ = "candidate_restaurants"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    gathering_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("gatherings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    poi_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="amap")
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    address: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    near_station: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    coord_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    coord_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_cost_est: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_source: Mapped[str] = mapped_column(String(24), nullable=False, default="amap")
    open_hours_raw: Mapped[str | None] = mapped_column(String(255), nullable=True)
    open_hours_source: Mapped[str] = mapped_column(String(24), nullable=False, default="amap")
    cuisine: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    tags: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    business_area: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    metro_distance_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rating: Mapped[float | None] = mapped_column(Float, nullable=True)
    data_quality: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class RouteEstimate(Base):
    __tablename__ = "route_estimates"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    gathering_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("gatherings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    restaurant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("candidate_restaurants.id", ondelete="CASCADE"), nullable=False
    )
    participant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("participants.id", ondelete="CASCADE"), nullable=False
    )
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="transit")
    duration_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    walk_distance_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    transit_cost_yuan: Mapped[float | None] = mapped_column(Float, nullable=True)
    eta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="amap")
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
