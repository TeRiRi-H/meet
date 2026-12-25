from datetime import timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.templates import render_group_message
from app.core.event_bus import BusEvent, EventBus
from app.core.exceptions import (
    ForbiddenError,
    RevisionConflictError,
    ValidationDomainError,
)
from app.core.security import FieldEncryptor, generate_secret_token, hash_token
from app.engine.types import DecisionResult
from app.models.gathering import Gathering
from app.models.participant import Participant
from app.models.restaurant import RouteEstimate
from app.models.vote import Vote
from app.schemas.views import (
    InviteToggleRequest,
    JoinParticipantRequest,
    UpdateMeRequest,
    VoteRequest,
)
from app.services.analytics_helper import record_event
from app.services.gathering import (
    GatheringService,
    _default_departure_time,
    append_activity,
    ensure_tz,
)
from app.services.privacy import PrivacyProjector


def verify_invite_token(gathering: Gathering, raw_token: str | None) -> bool:
    if not gathering.invite_enabled or not gathering.invite_token_hash or not raw_token:
        return False
    return hash_token(raw_token) == gathering.invite_token_hash


async def find_participant_by_token(
    session: AsyncSession,
    gathering: Gathering,
    raw_token: str | None,
) -> Participant | None:
    if not raw_token:
        return None
    stmt = select(Participant).where(
        Participant.gathering_id == gathering.id,
        Participant.token_hash == hash_token(raw_token),
    )
    return (await session.execute(stmt)).scalar_one_or_none()


class CollaborationService:
    """Manages V2 invite links, zero-login participants, voting, and SSE events."""

    def __init__(
        self,
        *,
        encryptor: FieldEncryptor,
        gathering_service: GatheringService,
        privacy_projector: PrivacyProjector,
        event_bus: EventBus,
    ) -> None:
        self._encryptor = encryptor
        self._gathering_service = gathering_service
        self._projector = privacy_projector
        self._event_bus = event_bus

    async def toggle_invite(
        self,
        session: AsyncSession,
        gathering: Gathering,
        req: InviteToggleRequest,
    ) -> dict[str, Any]:
        raw_invite_token: str | None = None
        if req.action == "disable":
            gathering.invite_enabled = False
        else:
            gathering.mode = "collab"
            gathering.invite_enabled = True
            raw_invite_token = generate_secret_token(24)
            gathering.invite_token_hash = hash_token(raw_invite_token)
        await session.commit()
        return {
            "share_code": gathering.share_code,
            "mode": gathering.mode,
            "invite_enabled": gathering.invite_enabled,
            "invite_token": raw_invite_token,
            "invite_path": (
                f"/g/{gathering.share_code}?t={raw_invite_token}" if raw_invite_token else None
            ),
        }

    async def join_participant(
        self,
        session: AsyncSession,
        gathering: Gathering,
        req: JoinParticipantRequest,
    ) -> tuple[Participant, str, dict[str, Any]]:
        if not verify_invite_token(gathering, req.invite_token):
            raise ForbiddenError("邀请链接已关闭或已失效")

        await self._gathering_service.bump_revision(
            session, gathering, req.expected_revision, atomic_only=(req.expected_revision is None)
        )
        raw_token = generate_secret_token(32)
        origin_payload = {
            "label": req.origin_label,
            "lng": req.origin_lng,
            "lat": req.origin_lat,
            "hub_id": req.hub_id,
        }
        depart_at = (
            ensure_tz(req.earliest_departure_at)
            if req.earliest_departure_at is not None
            else _default_departure_time(ensure_tz(gathering.target_time))
        )
        budget_level = (
            "must"
            if (req.budget_max is not None and req.budget_level.value == "any")
            else req.budget_level.value
        )
        participant = Participant(
            gathering_id=gathering.id,
            token_hash=hash_token(raw_token),
            display_name=req.display_name.strip(),
            role="member",
            status="ready",
            origin_encrypted=self._encryptor.encrypt_json(origin_payload),
            budget_max_encrypted=(
                self._encryptor.encrypt_str(str(req.budget_max))
                if req.budget_max is not None
                else None
            ),
            budget_level=budget_level,
            private_note_encrypted=(
                self._encryptor.encrypt_str(req.private_note) if req.private_note else None
            ),
            earliest_departure_at=depart_at,
            travel_mode=req.travel_mode.value,
            dietary_tags=req.dietary_tags,
            dietary_level=req.dietary_level.value,
            preferred_cuisines=[kw.strip() for kw in req.preferred_cuisines if kw.strip()],
            max_commute_min=req.max_commute_min,
        )
        append_activity(
            gathering,
            actor_label=participant.display_name,
            action="member_joined",
            summary=f"「{participant.display_name}」加入了聚餐并提交了条件",
        )
        session.add(participant)
        await session.flush()

        snapshot = await self._gathering_service.compute_and_persist_snapshot(
            session, gathering, refresh_routes=True
        )
        await record_event(
            session,
            "participant_submitted",
            is_demo=gathering.is_demo,
            gathering_id=gathering.id,
            metadata={"revision": gathering.revision},
        )
        await session.commit()

        await self._publish_snapshot_event(gathering.id, gathering.revision, snapshot.outcome_type)
        view = await self._projector.build_collab_view(
            session, gathering, viewer_role="participant", viewer_participant=participant
        )
        return participant, raw_token, view.model_dump(mode="json")

    async def update_me(
        self,
        session: AsyncSession,
        gathering: Gathering,
        participant: Participant,
        req: UpdateMeRequest,
    ) -> dict[str, Any]:
        # Member-isolated optimistic concurrency: unrelated members never collide with 409.
        if (
            req.expected_participant_version is not None
            and req.expected_participant_version != participant.row_version
        ):
            raise RevisionConflictError(
                "你的个人条件已被另一窗口更新，请刷新后重试",
                details={"conflict_fields": ["participant"]},
            )
        await self._gathering_service.bump_revision(
            session, gathering, req.expected_revision, atomic_only=(req.expected_revision is None)
        )
        refresh_routes = False
        sensitive_changed = False
        non_sensitive_notes: list[str] = []

        if req.display_name is not None:
            participant.display_name = req.display_name.strip()
        if req.origin_lng is not None and req.origin_lat is not None:
            label = req.origin_label or "已选站点"
            participant.origin_encrypted = self._encryptor.encrypt_json(
                {
                    "label": label,
                    "lng": req.origin_lng,
                    "lat": req.origin_lat,
                    "hub_id": req.hub_id,
                }
            )
            refresh_routes = True
            sensitive_changed = True
        if req.earliest_departure_at is not None:
            participant.earliest_departure_at = ensure_tz(req.earliest_departure_at)
            non_sensitive_notes.append(
                f"出发时间改为 {participant.earliest_departure_at.strftime('%H:%M')}"
            )
        elif req.late_by_minutes is not None:
            participant.earliest_departure_at = ensure_tz(
                participant.earliest_departure_at
            ) + timedelta(minutes=req.late_by_minutes)
            non_sensitive_notes.append(f"出发时间延后了 {req.late_by_minutes} 分钟")
        if req.travel_mode is not None and req.travel_mode.value != participant.travel_mode:
            participant.travel_mode = req.travel_mode.value
            refresh_routes = True
            sensitive_changed = True
        if req.budget_max is not None:
            participant.budget_max_encrypted = self._encryptor.encrypt_str(str(req.budget_max))
            sensitive_changed = True
        if req.budget_level is not None:
            participant.budget_level = req.budget_level.value
            sensitive_changed = True
        if req.dietary_tags is not None:
            participant.dietary_tags = req.dietary_tags
            non_sensitive_notes.append("更新了忌口偏好")
        if req.dietary_level is not None:
            participant.dietary_level = req.dietary_level.value
        if req.preferred_cuisines is not None:
            participant.preferred_cuisines = [
                kw.strip() for kw in req.preferred_cuisines if kw.strip()
            ]
            non_sensitive_notes.append("更新了想吃的菜系")
        if req.clear_max_commute:
            participant.max_commute_min = None
            non_sensitive_notes.append("取消了通勤时间上限")
        elif req.max_commute_min is not None:
            participant.max_commute_min = req.max_commute_min
            non_sensitive_notes.append(f"通勤预期调整为 {req.max_commute_min} 分钟内")
        if req.private_note is not None:
            participant.private_note_encrypted = (
                self._encryptor.encrypt_str(req.private_note) if req.private_note else None
            )
            sensitive_changed = True
        if req.status is not None:
            participant.status = req.status
            if req.status == "withdrawn":
                non_sensitive_notes.append("本次临时退出")
        if req.withdraw_reason is not None:
            participant.withdraw_reason = req.withdraw_reason

        participant.row_version = int(participant.row_version or 1) + 1

        if sensitive_changed:
            append_activity(
                gathering,
                actor_label="成员",
                action="sensitive_update",
                summary="有成员更新了出行或预算条件，方案已重算",
                privacy_redacted=True,
            )
        elif non_sensitive_notes:
            append_activity(
                gathering,
                actor_label=participant.display_name,
                action="member_update",
                summary=f"「{participant.display_name}」{'，'.join(non_sensitive_notes)}",
                privacy_redacted=False,
            )

        if refresh_routes:
            await session.execute(
                delete(RouteEstimate).where(
                    RouteEstimate.gathering_id == gathering.id,
                    RouteEstimate.participant_id == participant.id,
                )
            )

        snapshot = await self._gathering_service.compute_and_persist_snapshot(
            session, gathering, refresh_routes=refresh_routes
        )
        await record_event(
            session,
            "constraints_changed",
            is_demo=gathering.is_demo,
            gathering_id=gathering.id,
            metadata={"source": "participant_update", "status": participant.status},
        )
        if req.status == "withdrawn":
            await record_event(
                session,
                "participant_withdrawn",
                is_demo=gathering.is_demo,
                gathering_id=gathering.id,
                metadata={"reason": req.withdraw_reason or "unspecified"},
            )
        await record_event(
            session,
            "recompute_resolved",
            is_demo=gathering.is_demo,
            gathering_id=gathering.id,
            metadata={"outcome_type": snapshot.outcome_type},
        )
        await session.commit()

        await self._publish_snapshot_event(gathering.id, gathering.revision, snapshot.outcome_type)
        view = await self._projector.build_collab_view(
            session, gathering, viewer_role="participant", viewer_participant=participant
        )
        decision = DecisionResult.model_validate(snapshot.result_payload)
        draft = render_group_message(decision, target_time=ensure_tz(gathering.target_time))
        payload = view.model_dump(mode="json")
        payload["group_message_draft"] = draft
        return payload

    async def delete_me(
        self,
        session: AsyncSession,
        gathering: Gathering,
        participant: Participant,
        reason: str | None = None,
    ) -> dict[str, Any]:
        await self._gathering_service.bump_revision(session, gathering, None, atomic_only=True)
        append_activity(
            gathering,
            actor_label=participant.display_name,
            action="member_deleted",
            summary=f"「{participant.display_name}」退出了聚餐并清空个人记录",
        )
        await record_event(
            session,
            "participant_withdrawn",
            is_demo=gathering.is_demo,
            gathering_id=gathering.id,
            metadata={"reason": reason or "self_deleted", "deleted": True},
        )
        await session.delete(participant)
        await session.flush()
        snapshot = await self._gathering_service.compute_and_persist_snapshot(
            session, gathering, refresh_routes=False
        )
        await session.commit()
        await self._publish_snapshot_event(gathering.id, gathering.revision, snapshot.outcome_type)
        return {"status": "deleted", "revision": gathering.revision}

    async def cast_vote(
        self,
        session: AsyncSession,
        gathering: Gathering,
        *,
        participant: Participant | None,
        is_host: bool,
        req: VoteRequest,
    ) -> dict[str, Any]:
        if req.expected_revision is not None and req.expected_revision != gathering.revision:
            raise RevisionConflictError()
        snapshot = await self._gathering_service.get_latest_snapshot(session, gathering.id)
        if snapshot is None:
            raise ValidationDomainError("尚无可供表态的方案快照")

        voter = participant
        if voter is None and is_host:
            voter = (
                await session.execute(
                    select(Participant)
                    .where(Participant.gathering_id == gathering.id, Participant.role == "host")
                    .limit(1)
                )
            ).scalar_one_or_none()
        if voter is None:
            raise ForbiddenError("未找到可表态的成员身份")

        existing = (
            await session.execute(
                select(Vote).where(
                    Vote.snapshot_id == snapshot.id,
                    Vote.participant_id == voter.id,
                    Vote.option_key == req.option_key,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            existing.stance = req.stance
            existing.note = req.note
            existing.revision = gathering.revision
        else:
            session.add(
                Vote(
                    snapshot_id=snapshot.id,
                    participant_id=voter.id,
                    revision=gathering.revision,
                    option_key=req.option_key,
                    stance=req.stance,
                    note=req.note,
                )
            )
        await session.commit()
        summary = await self._projector.build_votes_summary(session, gathering, snapshot, voter.id)
        await self._event_bus.publish(
            str(gathering.id),
            BusEvent(
                event_type="vote_updated",
                payload={
                    "revision": gathering.revision,
                    "votes_summary": [item.model_dump() for item in summary],
                },
                revision=gathering.revision,
            ),
        )
        return {
            "revision": gathering.revision,
            "votes_summary": [item.model_dump() for item in summary],
        }

    async def _publish_snapshot_event(
        self,
        gathering_id: object,
        revision: int,
        outcome_type: str,
    ) -> None:
        await self._event_bus.publish(
            str(gathering_id),
            BusEvent(
                event_type="snapshot_updated",
                payload={
                    "revision": revision,
                    "is_stale": False,
                    "outcome_type": outcome_type,
                },
                revision=revision,
            ),
        )
