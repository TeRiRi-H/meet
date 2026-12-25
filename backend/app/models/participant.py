import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JSONType, utcnow


class Participant(Base):
    __tablename__ = "participants"
    __table_args__ = (Index("ix_participants_gathering_status", "gathering_id", "status"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    gathering_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("gatherings.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="member")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ready")
    origin_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    budget_max_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    budget_level: Mapped[str] = mapped_column(String(16), nullable=False, default="any")
    private_note_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    earliest_departure_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    travel_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="transit")
    dietary_tags: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    dietary_level: Mapped[str] = mapped_column(String(16), nullable=False, default="must")
    preferred_cuisines: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    max_commute_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    withdraw_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
