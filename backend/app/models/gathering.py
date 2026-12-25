import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JSONType, utcnow


class Gathering(Base):
    __tablename__ = "gatherings"
    __table_args__ = (Index("ix_gatherings_status_target_time", "status", "target_time"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    share_code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False, index=True)
    host_memory_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("memory_profiles.id", ondelete="SET NULL"), nullable=True
    )
    host_secret_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="solo")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    title: Mapped[str] = mapped_column(String(120), nullable=False, default="周末约饭")
    city: Mapped[str] = mapped_column(String(32), nullable=False, default="beijing")
    target_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    dining_duration_min: Mapped[int] = mapped_column(Integer, nullable=False, default=90)
    strict_arrival_time: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    cuisine_keywords: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    activity_log: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    strategy: Mapped[str] = mapped_column(String(32), nullable=False, default="minimax")
    prioritize_member_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    locked_restaurant_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    confirmed_restaurant_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    confirmed_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_message: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    invite_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    invite_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    privacy_cleaned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
