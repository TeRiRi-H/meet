import uuid
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.templates import render_final_notice
from app.core.security import FieldEncryptor
from app.engine.types import DecisionResult, TravelMode
from app.models.gathering import Gathering
from app.models.participant import Participant
from app.models.restaurant import CandidateRestaurant
from app.models.snapshot import DecisionSnapshot
from app.models.vote import Vote
from app.schemas.views import (
    ActivityLogEntry,
    CollabGatheringView,
    CollabMemberSummary,
    MyParticipantProfile,
    PublicGatheringSummary,
    VoteCountSummary,
    scrub_decision_for_collab,
)
from app.services.export import build_navigation_links
from app.services.gathering import GatheringService, ensure_tz


class PrivacyProjector:
    """Physical DTO projection layer enforcing role-based privacy boundaries."""

    def __init__(self, encryptor: FieldEncryptor, gathering_service: GatheringService) -> None:
        self._encryptor = encryptor
        self._gathering_service = gathering_service

    async def build_public_summary(
        self,
        session: AsyncSession,
        gathering: Gathering,
    ) -> PublicGatheringSummary:
        participants = list(
            (
                await session.execute(
                    select(Participant).where(Participant.gathering_id == gathering.id)
                )
            ).scalars()
        )
        active = [p for p in participants if p.status != "withdrawn"]
        snapshot = await self._gathering_service.get_latest_snapshot(session, gathering.id)
        decision = DecisionResult.model_validate(snapshot.result_payload) if snapshot else None

        max_duration: int | None = None
        if decision and decision.recommended:
            max_duration = decision.recommended.max_duration_min
        elif decision and decision.conflict_options:
            durs = [o.max_duration_min for o in decision.conflict_options if o.max_duration_min]
            max_duration = min(durs) if durs else None

        conf_name: str | None = None
        conf_addr: str | None = None
        if gathering.confirmed_restaurant_id:
            rest = (
                await session.execute(
                    select(CandidateRestaurant).where(
                        CandidateRestaurant.id == gathering.confirmed_restaurant_id
                    )
                )
            ).scalar_one_or_none()
            if rest:
                conf_name = rest.name
                conf_addr = rest.address

        return PublicGatheringSummary(
            share_code=gathering.share_code,
            title=gathering.title,
            city=gathering.city,
            mode=gathering.mode,
            status=gathering.status,
            target_time=ensure_tz(gathering.target_time),
            dining_duration_min=gathering.dining_duration_min,
            cuisine_keywords=list(gathering.cuisine_keywords or []),
            invite_enabled=gathering.invite_enabled,
            participants_count=len(active),
            ready_count=sum(1 for p in active if p.status == "ready"),
            max_duration_min=max_duration,
            confirmed_restaurant_name=conf_name,
            confirmed_restaurant_address=conf_addr,
            confirmed_time=(
                ensure_tz(gathering.confirmed_time) if gathering.confirmed_time else None
            ),
        )

    async def build_votes_summary(
        self,
        session: AsyncSession,
        gathering: Gathering,
        snapshot: DecisionSnapshot | None,
        viewer_participant_id: uuid.UUID | None = None,
    ) -> list[VoteCountSummary]:
        if snapshot is None:
            return []
        votes = list(
            (await session.execute(select(Vote).where(Vote.snapshot_id == snapshot.id))).scalars()
        )
        buckets: dict[str, VoteCountSummary] = {}
        for vote in votes:
            summary = buckets.setdefault(
                vote.option_key,
                VoteCountSummary(
                    option_key=vote.option_key,
                    is_stale=(vote.revision < gathering.revision or snapshot.is_stale),
                ),
            )
            if vote.stance == "approve":
                summary.approve += 1
            elif vote.stance == "acceptable":
                summary.acceptable += 1
            elif vote.stance == "reject":
                summary.reject += 1
            if viewer_participant_id and vote.participant_id == viewer_participant_id:
                summary.my_stance = vote.stance
        return list(buckets.values())

    async def build_collab_view(
        self,
        session: AsyncSession,
        gathering: Gathering,
        *,
        viewer_role: Literal["host", "participant"],
        viewer_participant: Participant | None = None,
    ) -> CollabGatheringView:
        participants = list(
            (
                await session.execute(
                    select(Participant).where(Participant.gathering_id == gathering.id)
                )
            ).scalars()
        )
        snapshot = await self._gathering_service.get_latest_snapshot(session, gathering.id)
        raw_decision = DecisionResult.model_validate(snapshot.result_payload) if snapshot else None
        decision = scrub_decision_for_collab(raw_decision) if raw_decision else None

        route_by_member: dict[str, Any] = {}
        target_ev = None
        if decision and decision.recommended:
            target_ev = decision.recommended
        elif decision and decision.conflict_options:
            target_ev = decision.conflict_options[0].evaluation
        if target_ev:
            route_by_member = {mr.member_id: mr for mr in target_ev.member_routes}

        summaries: list[CollabMemberSummary] = []
        for p in participants:
            mr = route_by_member.get(str(p.id))
            summaries.append(
                CollabMemberSummary(
                    id=str(p.id),
                    display_name=p.display_name,
                    role=p.role,
                    status=p.status,
                    duration_min=mr.duration_min if mr else None,
                    eta=mr.eta if mr else None,
                    late_by_min=mr.late_by_min if mr else 0,
                    has_late_risk=bool(mr and mr.late_by_min > 0),
                )
            )

        nav_links: dict[str, str] = {}
        target_rest_id = (
            gathering.confirmed_restaurant_id
            if gathering.confirmed_restaurant_id
            else (
                uuid.UUID(decision.recommended.restaurant_id)
                if decision and decision.recommended
                else None
            )
        )
        if target_rest_id is not None:
            rest = (
                await session.execute(
                    select(CandidateRestaurant).where(CandidateRestaurant.id == target_rest_id)
                )
            ).scalar_one_or_none()
            if rest is not None:
                mode = (
                    TravelMode(viewer_participant.travel_mode)
                    if viewer_participant is not None
                    else TravelMode.TRANSIT
                )
                nav_links = build_navigation_links(rest.name, rest.coord_lng, rest.coord_lat, mode)

        my_profile: MyParticipantProfile | None = None
        if viewer_participant is not None:
            origin = (
                self._encryptor.decrypt_json(viewer_participant.origin_encrypted)
                if viewer_participant.origin_encrypted
                else None
            )
            budget_raw = (
                self._encryptor.decrypt_str(viewer_participant.budget_max_encrypted)
                if viewer_participant.budget_max_encrypted
                else None
            )
            note_val = (
                self._encryptor.decrypt_str(viewer_participant.private_note_encrypted)
                if viewer_participant.private_note_encrypted
                else None
            )
            my_profile = MyParticipantProfile(
                id=str(viewer_participant.id),
                display_name=viewer_participant.display_name,
                role=viewer_participant.role,
                status=viewer_participant.status,
                origin_label=origin.get("label") if origin else None,
                earliest_departure_at=ensure_tz(viewer_participant.earliest_departure_at),
                travel_mode=TravelMode(viewer_participant.travel_mode),
                budget_max=int(budget_raw) if budget_raw and budget_raw.isdigit() else None,
                budget_level=viewer_participant.budget_level,  # type: ignore[arg-type]
                dietary_tags=list(viewer_participant.dietary_tags or []),
                dietary_level=viewer_participant.dietary_level,  # type: ignore[arg-type]
                preferred_cuisines=list(viewer_participant.preferred_cuisines or []),
                max_commute_min=viewer_participant.max_commute_min,
                row_version=int(viewer_participant.row_version or 1),
                private_note=note_val,
                navigation_links=nav_links,
            )

        votes_summary = await self.build_votes_summary(
            session,
            gathering,
            snapshot,
            viewer_participant.id if viewer_participant else None,
        )
        approved_count = sum(v.approve + v.acceptable for v in votes_summary)
        final_notice_draft: str | None = None
        if decision and (gathering.confirmed_restaurant_id or decision.recommended):
            rec = decision.recommended
            final_rest_name = rec.name if rec else "待定餐厅"
            final_station = rec.near_station if rec else ""
            final_cost = rec.avg_cost_est if rec else None
            if target_rest_id is not None:
                rest_row = (
                    await session.execute(
                        select(CandidateRestaurant).where(CandidateRestaurant.id == target_rest_id)
                    )
                ).scalar_one_or_none()
                if rest_row is not None:
                    final_rest_name = rest_row.name
                    final_station = rest_row.near_station
                    final_cost = rest_row.avg_cost_est
            final_notice_draft = render_final_notice(
                target_time=ensure_tz(gathering.confirmed_time or gathering.target_time),
                restaurant_name=final_rest_name,
                near_station=final_station,
                avg_cost_est=final_cost,
                max_duration_min=rec.max_duration_min if rec else None,
                approved_count=approved_count,
                total_members=sum(1 for p in participants if p.status != "withdrawn"),
                nav_url=nav_links.get("amap"),
            )

        recent_changes = [
            ActivityLogEntry.model_validate(item) for item in (gathering.activity_log or [])
        ]

        return CollabGatheringView(
            id=str(gathering.id),
            share_code=gathering.share_code,
            title=gathering.title,
            mode=gathering.mode,
            status=gathering.status,
            is_demo=gathering.is_demo,
            city=gathering.city,
            revision=gathering.revision,
            is_stale=bool(snapshot.is_stale) if snapshot else False,
            target_time=ensure_tz(gathering.target_time),
            strict_arrival_time=bool(gathering.strict_arrival_time),
            dining_duration_min=gathering.dining_duration_min,
            cuisine_keywords=list(gathering.cuisine_keywords or []),
            strategy=gathering.strategy,
            locked_restaurant_id=(
                str(gathering.locked_restaurant_id) if gathering.locked_restaurant_id else None
            ),
            confirmed_restaurant_id=(
                str(gathering.confirmed_restaurant_id)
                if gathering.confirmed_restaurant_id
                else None
            ),
            confirmed_time=(
                ensure_tz(gathering.confirmed_time) if gathering.confirmed_time else None
            ),
            confirmed_message=gathering.confirmed_message,
            final_notice_draft=final_notice_draft,
            invite_enabled=gathering.invite_enabled,
            viewer_role=viewer_role,
            participants_summary=summaries,
            my_profile=my_profile,
            decision=decision,
            votes_summary=votes_summary,
            recent_changes=recent_changes,
            navigation_links=nav_links,
        )

    async def build_view(
        self,
        session: AsyncSession,
        gathering: Gathering,
        *,
        viewer_role: Literal["host", "participant"],
        viewer_participant: Participant | None = None,
    ) -> dict[str, Any]:
        if gathering.mode == "solo" and viewer_role == "host":
            return await self._gathering_service.build_solo_host_view(session, gathering)
        collab_view = await self.build_collab_view(
            session,
            gathering,
            viewer_role=viewer_role,
            viewer_participant=viewer_participant,
        )
        return collab_view.model_dump(mode="json")
