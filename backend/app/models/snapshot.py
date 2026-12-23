import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JSONType, utcnow


class DecisionSnapshot(Base):
    __tablename__ = "decision_snapshots"
    __table_args__ = (
        Index("ix_decision_snapshots_gathering_revision", "gathering_id", "revision"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    gathering_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("gatherings.id", ondelete="CASCADE"), nullable=False
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    is_stale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    outcome_type: Mapped[str] = mapped_column(String(32), nullable=False)
    explanation: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    effective_budget_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ranked_options: Mapped[list[Any]] = mapped_column(JSONType, nullable=False, default=list)
    conflict_options: Mapped[list[Any]] = mapped_column(JSONType, nullable=False, default=list)
    result_payload: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
