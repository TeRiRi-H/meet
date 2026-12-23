"""Initial 11-table schema for Penggemian.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSONType = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "memory_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("memory_token_hash", sa.String(length=64), nullable=False),
        sa.Column("recovery_code_hash", sa.String(length=64), nullable=True),
        sa.Column("memory_opt_in", sa.Boolean(), nullable=False),
        sa.Column("preferences_encrypted", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("recovery_code_hash"),
    )
    op.create_index(
        "ix_memory_profiles_memory_token_hash",
        "memory_profiles",
        ["memory_token_hash"],
        unique=True,
    )

    op.create_table(
        "gatherings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("share_code", sa.String(length=16), nullable=False),
        sa.Column("host_memory_id", sa.Uuid(), nullable=True),
        sa.Column("host_secret_hash", sa.String(length=64), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("city", sa.String(length=32), nullable=False),
        sa.Column("target_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dining_duration_min", sa.Integer(), nullable=False),
        sa.Column("cuisine_keywords", JSONType, nullable=False),
        sa.Column("strategy", sa.String(length=32), nullable=False),
        sa.Column("prioritize_member_id", sa.Uuid(), nullable=True),
        sa.Column("locked_restaurant_id", sa.Uuid(), nullable=True),
        sa.Column("confirmed_restaurant_id", sa.Uuid(), nullable=True),
        sa.Column("confirmed_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_message", sa.String(length=1000), nullable=True),
        sa.Column("invite_token_hash", sa.String(length=64), nullable=True),
        sa.Column("invite_enabled", sa.Boolean(), nullable=False),
        sa.Column("privacy_cleaned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["host_memory_id"], ["memory_profiles.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_gatherings_share_code", "gatherings", ["share_code"], unique=True)
    op.create_index("ix_gatherings_status_target_time", "gatherings", ["status", "target_time"])

    op.create_table(
        "participants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("gathering_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=True),
        sa.Column("display_name", sa.String(length=64), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("origin_encrypted", sa.Text(), nullable=True),
        sa.Column("budget_max_encrypted", sa.Text(), nullable=True),
        sa.Column("budget_level", sa.String(length=16), nullable=False),
        sa.Column("private_note_encrypted", sa.Text(), nullable=True),
        sa.Column("earliest_departure_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("travel_mode", sa.String(length=16), nullable=False),
        sa.Column("dietary_tags", JSONType, nullable=False),
        sa.Column("dietary_level", sa.String(length=16), nullable=False),
        sa.Column("withdraw_reason", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["gathering_id"], ["gatherings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_participants_gathering_status", "participants", ["gathering_id", "status"])

    op.create_table(
        "candidate_restaurants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("gathering_id", sa.Uuid(), nullable=False),
        sa.Column("poi_id", sa.String(length=64), nullable=True),
        sa.Column("source", sa.String(length=24), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("address", sa.String(length=255), nullable=False),
        sa.Column("near_station", sa.String(length=80), nullable=False),
        sa.Column("coord_lng", sa.Float(), nullable=True),
        sa.Column("coord_lat", sa.Float(), nullable=True),
        sa.Column("avg_cost_est", sa.Integer(), nullable=True),
        sa.Column("cost_source", sa.String(length=24), nullable=False),
        sa.Column("open_hours_raw", sa.String(length=255), nullable=True),
        sa.Column("open_hours_source", sa.String(length=24), nullable=False),
        sa.Column("cuisine", sa.String(length=64), nullable=False),
        sa.Column("tags", JSONType, nullable=False),
        sa.Column("business_area", sa.String(length=64), nullable=False),
        sa.Column("metro_distance_m", sa.Integer(), nullable=True),
        sa.Column("rating", sa.Float(), nullable=True),
        sa.Column("data_quality", JSONType, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["gathering_id"], ["gatherings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_candidate_restaurants_gathering_id", "candidate_restaurants", ["gathering_id"]
    )

    op.create_table(
        "route_estimates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("gathering_id", sa.Uuid(), nullable=False),
        sa.Column("restaurant_id", sa.Uuid(), nullable=False),
        sa.Column("participant_id", sa.Uuid(), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("duration_min", sa.Integer(), nullable=True),
        sa.Column("walk_distance_m", sa.Integer(), nullable=True),
        sa.Column("transit_cost_yuan", sa.Float(), nullable=True),
        sa.Column("eta", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source", sa.String(length=24), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["gathering_id"], ["gatherings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["participant_id"], ["participants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["restaurant_id"], ["candidate_restaurants.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_route_estimates_gathering_id", "route_estimates", ["gathering_id"])

    op.create_table(
        "decision_snapshots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("gathering_id", sa.Uuid(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("is_stale", sa.Boolean(), nullable=False),
        sa.Column("outcome_type", sa.String(length=32), nullable=False),
        sa.Column("explanation", sa.String(length=500), nullable=False),
        sa.Column("effective_budget_max", sa.Integer(), nullable=True),
        sa.Column("ranked_options", JSONType, nullable=False),
        sa.Column("conflict_options", JSONType, nullable=False),
        sa.Column("result_payload", JSONType, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["gathering_id"], ["gatherings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_decision_snapshots_gathering_revision",
        "decision_snapshots",
        ["gathering_id", "revision"],
    )

    op.create_table(
        "votes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), nullable=False),
        sa.Column("participant_id", sa.Uuid(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("option_key", sa.String(length=64), nullable=False),
        sa.Column("stance", sa.String(length=16), nullable=False),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["participant_id"], ["participants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["snapshot_id"], ["decision_snapshots.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "snapshot_id", "participant_id", "option_key", name="uq_votes_snapshot_member_option"
        ),
    )
    op.create_index("ix_votes_snapshot_id", "votes", ["snapshot_id"])

    op.create_table(
        "poi_cache",
        sa.Column("cache_key", sa.String(length=160), nullable=False),
        sa.Column("city", sa.String(length=32), nullable=False),
        sa.Column("geohash_5", sa.String(length=16), nullable=False),
        sa.Column("payload", JSONType, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("cache_key"),
    )
    op.create_index("ix_poi_cache_expires_at", "poi_cache", ["expires_at"])

    op.create_table(
        "route_cache",
        sa.Column("cache_key", sa.String(length=192), nullable=False),
        sa.Column("payload", JSONType, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("cache_key"),
    )
    op.create_index("ix_route_cache_expires_at", "route_cache", ["expires_at"])

    op.create_table(
        "weather_cache",
        sa.Column("cache_key", sa.String(length=128), nullable=False),
        sa.Column("payload", JSONType, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("cache_key"),
    )
    op.create_index("ix_weather_cache_expires_at", "weather_cache", ["expires_at"])

    op.create_table(
        "analytics_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("gathering_id", sa.Uuid(), nullable=True),
        sa.Column("host_key", sa.String(length=64), nullable=True),
        sa.Column("event_name", sa.String(length=64), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("event_metadata", JSONType, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["gathering_id"], ["gatherings.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_analytics_events_name_demo_created",
        "analytics_events",
        ["event_name", "is_demo", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_analytics_events_name_demo_created", table_name="analytics_events")
    op.drop_table("analytics_events")
    op.drop_index("ix_weather_cache_expires_at", table_name="weather_cache")
    op.drop_table("weather_cache")
    op.drop_index("ix_route_cache_expires_at", table_name="route_cache")
    op.drop_table("route_cache")
    op.drop_index("ix_poi_cache_expires_at", table_name="poi_cache")
    op.drop_table("poi_cache")
    op.drop_index("ix_votes_snapshot_id", table_name="votes")
    op.drop_table("votes")
    op.drop_index("ix_decision_snapshots_gathering_revision", table_name="decision_snapshots")
    op.drop_table("decision_snapshots")
    op.drop_index("ix_route_estimates_gathering_id", table_name="route_estimates")
    op.drop_table("route_estimates")
    op.drop_index("ix_candidate_restaurants_gathering_id", table_name="candidate_restaurants")
    op.drop_table("candidate_restaurants")
    op.drop_index("ix_participants_gathering_status", table_name="participants")
    op.drop_table("participants")
    op.drop_index("ix_gatherings_status_target_time", table_name="gatherings")
    op.drop_index("ix_gatherings_share_code", table_name="gatherings")
    op.drop_table("gatherings")
    op.drop_index("ix_memory_profiles_memory_token_hash", table_name="memory_profiles")
    op.drop_table("memory_profiles")
