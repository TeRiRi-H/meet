"""v2.1 enhancements: optional single-page planner fields, concurrency & activity log.

Revision ID: 0002_v21_enhancements
Revises: 0001_initial
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_v21_enhancements"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSONType = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.add_column(
        "gatherings",
        sa.Column(
            "strict_arrival_time",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    op.add_column(
        "gatherings",
        sa.Column(
            "activity_log",
            JSONType,
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    op.add_column(
        "participants",
        sa.Column(
            "preferred_cuisines",
            JSONType,
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    op.add_column(
        "participants",
        sa.Column("max_commute_min", sa.Integer(), nullable=True),
    )
    op.add_column(
        "participants",
        sa.Column(
            "row_version",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("'1'"),
        ),
    )


def downgrade() -> None:
    op.drop_column("participants", "row_version")
    op.drop_column("participants", "max_commute_min")
    op.drop_column("participants", "preferred_cuisines")
    op.drop_column("gatherings", "activity_log")
    op.drop_column("gatherings", "strict_arrival_time")
