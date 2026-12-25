import uuid
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.fact_verifier import FactVerifier
from app.agent.patcher import AgentPatcher
from app.agent.templates import render_final_notice, render_group_message
from app.core.event_bus import BusEvent, EventBus
from app.core.exceptions import (
    ForbiddenError,
    NotFoundError,
    RevisionConflictError,
    ValidationDomainError,
)
from app.core.security import FieldEncryptor, generate_secret_token, generate_share_code, hash_token
from app.engine.conflict_resolver import evaluate_gathering
from app.engine.types import (
    ConstraintLevel,
    DecisionResult,
    EngineInput,
    MemberInput,
    ParticipantStatus,
    RestaurantInput,
    RouteInput,
    SortStrategy,
    TravelMode,
)
from app.engine.validator import parse_open_windows
from app.models.gathering import Gathering
from app.models.participant import Participant
from app.models.restaurant import CandidateRestaurant, RouteEstimate
from app.models.snapshot import DecisionSnapshot
from app.models.vote import Vote
from app.providers.amap import WeightedOrigin, select_search_centers
from app.providers.base import ExternalRestaurant, RouteResult
from app.providers.city_hubs import CityHubRegistry, Coord
from app.providers.factory import ProviderBundle
from app.schemas.gathering import (
    BatchImportRequest,
    ConfirmGatheringRequest,
    CreateGatheringRequest,
    ManualRestaurantRequest,
    RecomputeRequest,
)
from app.services.analytics_helper import record_event
from app.services.export import build_navigation_links

CST = timezone(timedelta(hours=8))


def ensure_tz(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=CST)
    return dt.astimezone(CST)


async def load_gathering_by_ref(session: AsyncSession, gathering_ref: str) -> Gathering:
    try:
        gid = uuid.UUID(gathering_ref)
        stmt = select(Gathering).where(Gathering.id == gid)
    except ValueError:
        stmt = select(Gathering).where(Gathering.share_code == gathering_ref)
    gathering = (await session.execute(stmt)).scalar_one_or_none()
    if gathering is None:
        raise NotFoundError("未找到对应的聚会")
    return gathering


def verify_host_secret(gathering: Gathering, raw_secret: str | None) -> bool:
    if not raw_secret:
        return False
    return hash_token(raw_secret) == gathering.host_secret_hash


def require_host_access(gathering: Gathering, raw_secret: str | None) -> None:
    if not verify_host_secret(gathering, raw_secret):
        raise ForbiddenError("需要发起人凭证才能执行此操作")


def _decrypt_origin(encryptor: FieldEncryptor, p: Participant) -> dict[str, Any] | None:
    if not p.origin_encrypted:
        return None
    return encryptor.decrypt_json(p.origin_encrypted)


def _decrypt_budget(encryptor: FieldEncryptor, p: Participant) -> int | None:
    if not p.budget_max_encrypted:
        return None
    raw = encryptor.decrypt_str(p.budget_max_encrypted)
    return int(raw) if raw.isdigit() else None


def _decrypt_note(encryptor: FieldEncryptor, p: Participant) -> str | None:
    if not p.private_note_encrypted:
        return None
    return encryptor.decrypt_str(p.private_note_encrypted)


def _default_target_time() -> datetime:
    now = datetime.now(CST)
    return now.replace(hour=19, minute=0, second=0, microsecond=0) + (
        timedelta(days=1) if now.hour >= 21 else timedelta(days=0)
    )


def _default_departure_time(target_time: datetime) -> datetime:
    return ensure_tz(target_time) - timedelta(minutes=50)


def append_activity(
    gathering: Gathering,
    *,
    actor_label: str,
    action: str,
    summary: str,
    privacy_redacted: bool = False,
) -> None:
    """Append a concise attribution item to gathering.activity_log (keeps latest 15)."""
    existing = list(gathering.activity_log or [])
    entry = {
        "id": uuid.uuid4().hex[:10],
        "at": datetime.now(UTC).isoformat(),
        "actor_label": actor_label,
        "action": action,
        "summary": summary,
        "privacy_redacted": privacy_redacted,
    }
    gathering.activity_log = [entry, *existing][:15]


def _to_member_input(encryptor: FieldEncryptor, p: Participant) -> MemberInput:
    status = ParticipantStatus.WITHDRAWN if p.status == "withdrawn" else ParticipantStatus.ACTIVE
    return MemberInput(
        id=str(p.id),
        display_name=p.display_name,
        earliest_departure_at=ensure_tz(p.earliest_departure_at),
        travel_mode=TravelMode(p.travel_mode),
        budget_max=_decrypt_budget(encryptor, p),
        budget_level=ConstraintLevel(p.budget_level),
        dietary_restrictions=list(p.dietary_tags or []),
        dietary_level=ConstraintLevel(p.dietary_level),
        preferred_cuisines=list(p.preferred_cuisines or []),
        max_commute_min=p.max_commute_min,
        status=status,
    )


def _to_restaurant_input(r: CandidateRestaurant) -> RestaurantInput:
    return RestaurantInput(
        id=str(r.id),
        name=r.name,
        address=r.address,
        near_station=r.near_station,
        avg_cost_est=r.avg_cost_est,
        cost_source=r.cost_source,
        open_hours_raw=r.open_hours_raw,
        open_windows=parse_open_windows(r.open_hours_raw),
        open_hours_source=r.open_hours_source,
        tags=list(r.tags or []),
        cuisine=r.cuisine,
        metro_distance_m=r.metro_distance_m,
        rating=r.rating,
        source=r.source,
    )


def _make_data_quality(avg_cost: int | None, open_hours: str | None) -> dict[str, str]:
    return {
        "cost": "verified" if avg_cost is not None else "unverified",
        "open_hours": "verified" if open_hours else "unverified",
    }


def _external_to_model(gathering_id: uuid.UUID, ext: ExternalRestaurant) -> CandidateRestaurant:
    return CandidateRestaurant(
        gathering_id=gathering_id,
        poi_id=ext.poi_id,
        source=ext.source,
        name=ext.name,
        address=ext.address,
        near_station=ext.near_station,
        coord_lng=ext.coord.lng,
        coord_lat=ext.coord.lat,
        avg_cost_est=ext.avg_cost_est,
        cost_source=ext.source,
        open_hours_raw=ext.open_hours_raw,
        open_hours_source=ext.source,
        cuisine=ext.cuisine,
        tags=ext.tags,
        business_area=ext.business_area,
        metro_distance_m=ext.metro_distance_m,
        rating=ext.rating,
        data_quality=_make_data_quality(ext.avg_cost_est, ext.open_hours_raw),
    )


class GatheringService:
    """Orchestrates V1/V2 gathering lifecycle, optimistic locking, and recomputation."""

    def __init__(
        self,
        *,
        encryptor: FieldEncryptor,
        city_hubs: CityHubRegistry,
        providers: ProviderBundle,
        event_bus: EventBus,
        agent_patcher: AgentPatcher,
        fact_verifier: FactVerifier | None = None,
    ) -> None:
        self._encryptor = encryptor
        self._city_hubs = city_hubs
        self._providers = providers
        self._event_bus = event_bus
        self._agent = agent_patcher
        self._verifier = fact_verifier or FactVerifier()

    def _resolve_city_meta(
        self,
        city: str,
        participants: list[Participant] | None = None,
    ) -> tuple[str, str]:
        meta = self._city_hubs.resolve_city_meta(city)
        if meta is not None:
            return meta
        if participants:
            for p in participants:
                origin = _decrypt_origin(self._encryptor, p)
                if not origin:
                    continue
                cc = str(origin.get("city_code") or "").strip()
                ac = str(origin.get("adcode") or "").strip()
                if cc or ac:
                    return cc or "010", ac or "110000"
        return "010", "110000"

    async def bump_revision(
        self,
        session: AsyncSession,
        gathering: Gathering,
        expected_revision: int | None = None,
        *,
        atomic_only: bool = False,
    ) -> int:
        if expected_revision is not None and not atomic_only:
            target_rev = expected_revision
            if gathering.revision != target_rev:
                raise RevisionConflictError()
            stmt = (
                update(Gathering)
                .where(Gathering.id == gathering.id, Gathering.revision == target_rev)
                .values(revision=target_rev + 1, updated_at=datetime.now(UTC))
            )
            result = await session.execute(stmt)
            if result.rowcount != 1:
                await session.rollback()
                raise RevisionConflictError()
            new_rev = target_rev + 1
        else:
            stmt = (
                update(Gathering)
                .where(Gathering.id == gathering.id)
                .values(revision=Gathering.revision + 1, updated_at=datetime.now(UTC))
                .returning(Gathering.revision)
            )
            new_rev = int((await session.execute(stmt)).scalar_one())

        await session.execute(
            update(DecisionSnapshot)
            .where(
                DecisionSnapshot.gathering_id == gathering.id, DecisionSnapshot.is_stale.is_(False)
            )
            .values(is_stale=True)
        )
        gathering.revision = new_rev
        return gathering.revision

    async def _discover_restaurants(
        self,
        session: AsyncSession,
        gathering: Gathering,
        participants: list[Participant],
    ) -> list[CandidateRestaurant]:
        coords: list[Coord] = []
        weighted_origins: list[WeightedOrigin] = []
        cuisine_counts: dict[str, int] = {}
        for p in participants:
            if p.status == "withdrawn":
                continue
            origin = _decrypt_origin(self._encryptor, p)
            if origin and "lng" in origin and "lat" in origin:
                coord = Coord(lng=float(origin["lng"]), lat=float(origin["lat"]))
                coords.append(coord)
                weighted_origins.append(
                    WeightedOrigin(coord=coord, mode=TravelMode(p.travel_mode))
                )
            for kw in p.preferred_cuisines or []:
                clean = kw.strip()
                if clean:
                    cuisine_counts[clean] = cuisine_counts.get(clean, 0) + 1
        for kw in gathering.cuisine_keywords or []:
            clean = kw.strip()
            if clean:
                cuisine_counts[clean] = cuisine_counts.get(clean, 0) + 1

        hot_hubs = self._city_hubs.get_hot_areas(gathering.city)
        all_hubs = self._city_hubs.get_all_hubs(gathering.city)
        centers = select_search_centers(
            coords,
            hot_hubs,
            max_centers=2,
            weighted_origins=weighted_origins or None,
            all_hubs=all_hubs or None,
        )
        top_keywords = [
            k
            for k, _ in sorted(cuisine_counts.items(), key=lambda pair: (-pair[1], pair[0]))[:2]
        ]
        search_terms: list[str | None] = top_keywords if top_keywords else [None]
        seen_ids: set[str] = set()
        pending_ext: list[ExternalRestaurant] = []
        poi_calls = 0
        # Perform all external provider calls before touching the DB session to avoid SQLite locks.
        for center in centers:
            for keyword in search_terms:
                found = await self._providers.location.search_restaurants(
                    gathering.city, center, radius_m=2500, keywords=keyword
                )
                poi_calls += 1
                for ext in found:
                    if ext.poi_id in seen_ids:
                        continue
                    seen_ids.add(ext.poi_id)
                    pending_ext.append(ext)
                    if len(pending_ext) >= 10:
                        break
                if len(pending_ext) >= 10:
                    break
            if len(pending_ext) >= 10:
                break

        models: list[CandidateRestaurant] = []
        for _ in range(poi_calls):
            await record_event(
                session,
                "provider_api_called",
                is_demo=gathering.is_demo,
                gathering_id=gathering.id,
                metadata={"provider": self._providers.mode, "kind": "poi"},
            )
        for ext in pending_ext:
            model = _external_to_model(gathering.id, ext)
            session.add(model)
            models.append(model)
        await session.commit()
        return models

    async def _compute_routes_for_pairs(
        self,
        session: AsyncSession,
        gathering: Gathering,
        participants: list[Participant],
        restaurants: list[CandidateRestaurant],
    ) -> None:
        city_code, _ = self._resolve_city_meta(gathering.city, participants)
        active = [p for p in participants if p.status != "withdrawn"]
        existing_rows = (
            await session.execute(
                select(
                    RouteEstimate.restaurant_id,
                    RouteEstimate.participant_id,
                    RouteEstimate.mode,
                ).where(RouteEstimate.gathering_id == gathering.id)
            )
        ).all()
        existing_keys: set[tuple[uuid.UUID, uuid.UUID, str]] = {
            (row[0], row[1], row[2]) for row in existing_rows
        }
        # Close any read transaction before invoking external providers that write caches.
        await session.commit()

        pending_routes: list[RouteEstimate] = []
        for rest in restaurants[:12]:
            if rest.coord_lng is None or rest.coord_lat is None:
                continue
            dest = Coord(lng=rest.coord_lng, lat=rest.coord_lat)
            for p in active:
                if (rest.id, p.id, p.travel_mode) in existing_keys:
                    continue
                origin = _decrypt_origin(self._encryptor, p)
                if not origin:
                    continue
                res: RouteResult = await self._providers.routing.estimate_route(
                    Coord(lng=float(origin["lng"]), lat=float(origin["lat"])),
                    dest,
                    city_code,
                    TravelMode(p.travel_mode),
                    ensure_tz(p.earliest_departure_at),
                    dest_id=rest.poi_id or str(rest.id),
                )
                pending_routes.append(
                    RouteEstimate(
                        gathering_id=gathering.id,
                        restaurant_id=rest.id,
                        participant_id=p.id,
                        mode=p.travel_mode,
                        duration_min=res.duration_min,
                        walk_distance_m=res.walk_distance_m,
                        transit_cost_yuan=res.transit_cost_yuan,
                        source=res.source,
                    )
                )
                existing_keys.add((rest.id, p.id, p.travel_mode))

        if pending_routes:
            session.add_all(pending_routes)
            await session.flush()

    async def compute_and_persist_snapshot(
        self,
        session: AsyncSession,
        gathering: Gathering,
        *,
        refresh_routes: bool = False,
    ) -> DecisionSnapshot:
        participants = list(
            (
                await session.execute(
                    select(Participant).where(Participant.gathering_id == gathering.id)
                )
            ).scalars()
        )
        restaurants = list(
            (
                await session.execute(
                    select(CandidateRestaurant).where(
                        CandidateRestaurant.gathering_id == gathering.id
                    )
                )
            ).scalars()
        )
        needs_discover = not restaurants and bool(participants)
        needs_routes = refresh_routes or not (
            await session.execute(
                select(RouteEstimate.id)
                .where(RouteEstimate.gathering_id == gathering.id)
                .limit(1)
            )
        ).first()
        if needs_discover or needs_routes:
            # Release any outer write lock before external providers persist caches on SQLite.
            await session.commit()
        if needs_discover:
            restaurants = await self._discover_restaurants(session, gathering, participants)
        if needs_routes:
            await self._compute_routes_for_pairs(session, gathering, participants, restaurants)

        routes = list(
            (
                await session.execute(
                    select(RouteEstimate).where(RouteEstimate.gathering_id == gathering.id)
                )
            ).scalars()
        )
        engine_input = EngineInput(
            target_time=ensure_tz(gathering.target_time),
            dining_duration_min=gathering.dining_duration_min,
            strict_arrival_time=bool(gathering.strict_arrival_time),
            strategy=SortStrategy(gathering.strategy),
            prioritize_member_id=(
                str(gathering.prioritize_member_id) if gathering.prioritize_member_id else None
            ),
            locked_restaurant_id=(
                str(gathering.locked_restaurant_id) if gathering.locked_restaurant_id else None
            ),
            privacy_mode=(gathering.mode == "collab"),
            members=[_to_member_input(self._encryptor, p) for p in participants],
            restaurants=[_to_restaurant_input(r) for r in restaurants],
            routes=[
                RouteInput(
                    restaurant_id=str(rt.restaurant_id),
                    member_id=str(rt.participant_id),
                    duration_min=rt.duration_min,
                    walk_distance_m=rt.walk_distance_m,
                    transit_cost_yuan=rt.transit_cost_yuan,
                    mode=TravelMode(rt.mode),
                    source=rt.source,
                )
                for rt in routes
            ],
            preferred_cuisines=list(gathering.cuisine_keywords or []),
        )
        decision = evaluate_gathering(engine_input)
        snapshot = DecisionSnapshot(
            gathering_id=gathering.id,
            revision=gathering.revision,
            is_stale=False,
            outcome_type=decision.outcome_type.value,
            explanation=decision.explanation[:500],
            effective_budget_max=decision.effective_budget_max,
            ranked_options=[item.model_dump(mode="json") for item in decision.ranked_options],
            conflict_options=[item.model_dump(mode="json") for item in decision.conflict_options],
            result_payload=decision.model_dump(mode="json"),
        )
        session.add(snapshot)
        await session.flush()
        return snapshot

    async def create_gathering(
        self,
        session: AsyncSession,
        req: CreateGatheringRequest,
    ) -> tuple[Gathering, str, DecisionSnapshot]:
        raw_host_secret = generate_secret_token()
        share_code = generate_share_code()
        resolved_target_time = (
            ensure_tz(req.target_time) if req.target_time is not None else _default_target_time()
        )
        strict_arrival = (
            req.strict_arrival_time
            if req.strict_arrival_time is not None
            else (req.target_time is not None)
        )
        aggregated_cuisines = list(
            dict.fromkeys(
                [
                    *[kw.strip() for kw in req.cuisine_keywords if kw.strip()],
                    *[
                        kw.strip()
                        for item in req.participants
                        for kw in item.preferred_cuisines
                        if kw.strip()
                    ],
                ]
            )
        )
        gathering = Gathering(
            share_code=share_code,
            host_secret_hash=hash_token(raw_host_secret),
            mode=req.mode,
            status="active",
            is_demo=req.is_demo,
            revision=1,
            title=req.title,
            city=req.city.lower(),
            target_time=resolved_target_time,
            strict_arrival_time=strict_arrival,
            dining_duration_min=req.dining_duration_min,
            cuisine_keywords=aggregated_cuisines,
            strategy=req.strategy.value,
        )
        append_activity(
            gathering,
            actor_label="发起人",
            action="created",
            summary=f"创建了 {len(req.participants)} 人约饭推荐",
        )
        session.add(gathering)
        await session.flush()

        for item in req.participants:
            budget_cipher = (
                self._encryptor.encrypt_str(str(item.budget_max))
                if item.budget_max is not None
                else None
            )
            budget_level = (
                ConstraintLevel.MUST.value
                if (item.budget_max is not None and item.budget_level == ConstraintLevel.ANY)
                else item.budget_level.value
            )
            note_cipher = (
                self._encryptor.encrypt_str(item.private_note) if item.private_note else None
            )
            depart_at = (
                ensure_tz(item.earliest_departure_at)
                if item.earliest_departure_at is not None
                else _default_departure_time(resolved_target_time)
            )
            session.add(
                Participant(
                    gathering_id=gathering.id,
                    display_name=item.display_name,
                    role=item.role,
                    status="ready",
                    origin_encrypted=self._encryptor.encrypt_json(item.origin.model_dump()),
                    budget_max_encrypted=budget_cipher,
                    budget_level=budget_level,
                    private_note_encrypted=note_cipher,
                    earliest_departure_at=depart_at,
                    travel_mode=item.travel_mode.value,
                    dietary_tags=item.dietary_tags,
                    dietary_level=item.dietary_level.value,
                    preferred_cuisines=[kw.strip() for kw in item.preferred_cuisines if kw.strip()],
                    max_commute_min=item.max_commute_min,
                )
            )
        await session.flush()

        snapshot = await self.compute_and_persist_snapshot(session, gathering, refresh_routes=True)
        await record_event(
            session,
            "gathering_created",
            is_demo=gathering.is_demo,
            gathering_id=gathering.id,
            host_key=gathering.host_secret_hash[:16],
            metadata={"mode": gathering.mode, "city": gathering.city},
        )
        await record_event(
            session,
            "proposal_generated",
            is_demo=gathering.is_demo,
            gathering_id=gathering.id,
            host_key=gathering.host_secret_hash[:16],
            metadata={"outcome_type": snapshot.outcome_type},
        )
        await session.commit()
        return gathering, raw_host_secret, snapshot

    async def get_latest_snapshot(
        self, session: AsyncSession, gathering_id: uuid.UUID
    ) -> DecisionSnapshot | None:
        stmt = (
            select(DecisionSnapshot)
            .where(DecisionSnapshot.gathering_id == gathering_id)
            .order_by(DecisionSnapshot.revision.desc(), DecisionSnapshot.created_at.desc())
            .limit(1)
        )
        return (await session.execute(stmt)).scalar_one_or_none()

    async def build_solo_host_view(
        self, session: AsyncSession, gathering: Gathering
    ) -> dict[str, Any]:
        participants = list(
            (
                await session.execute(
                    select(Participant).where(Participant.gathering_id == gathering.id)
                )
            ).scalars()
        )
        snapshot = await self.get_latest_snapshot(session, gathering.id)
        decision = DecisionResult.model_validate(snapshot.result_payload) if snapshot else None
        restaurants = list(
            (
                await session.execute(
                    select(CandidateRestaurant).where(
                        CandidateRestaurant.gathering_id == gathering.id
                    )
                )
            ).scalars()
        )
        rest_by_id = {str(r.id): r for r in restaurants}
        nav_links: dict[str, str] = {}
        target_rest_id = (
            str(gathering.confirmed_restaurant_id)
            if gathering.confirmed_restaurant_id
            else (decision.recommended.restaurant_id if decision and decision.recommended else None)
        )
        if target_rest_id and target_rest_id in rest_by_id:
            r = rest_by_id[target_rest_id]
            nav_links = build_navigation_links(r.name, r.coord_lng, r.coord_lat)

        members_payload: list[dict[str, Any]] = []
        for p in participants:
            origin = _decrypt_origin(self._encryptor, p)
            members_payload.append(
                {
                    "id": str(p.id),
                    "display_name": p.display_name,
                    "role": p.role,
                    "status": p.status,
                    "origin_label": origin.get("label") if origin else None,
                    "earliest_departure_at": ensure_tz(p.earliest_departure_at).isoformat(),
                    "travel_mode": p.travel_mode,
                    "budget_max": _decrypt_budget(self._encryptor, p),
                    "budget_level": p.budget_level,
                    "dietary_tags": p.dietary_tags,
                    "preferred_cuisines": list(p.preferred_cuisines or []),
                    "max_commute_min": p.max_commute_min,
                    "row_version": p.row_version,
                    "private_note": _decrypt_note(self._encryptor, p),
                }
            )

        approved_count = 0
        if snapshot is not None:
            votes_stmt = select(Vote).where(Vote.snapshot_id == snapshot.id)
            votes = list((await session.execute(votes_stmt)).scalars())
            approved_count = sum(1 for v in votes if v.stance in {"approve", "acceptable"})

        group_draft = (
            render_group_message(decision, target_time=ensure_tz(gathering.target_time))
            if decision
            else ""
        )
        final_notice_draft = ""
        if decision and (gathering.confirmed_restaurant_id or decision.recommended):
            chosen_rest = rest_by_id.get(target_rest_id) if target_rest_id else None
            rec = decision.recommended
            final_notice_draft = render_final_notice(
                target_time=ensure_tz(gathering.confirmed_time or gathering.target_time),
                restaurant_name=(
                    chosen_rest.name if chosen_rest else (rec.name if rec else "待定餐厅")
                ),
                near_station=(
                    chosen_rest.near_station if chosen_rest else (rec.near_station if rec else "")
                ),
                avg_cost_est=(
                    chosen_rest.avg_cost_est if chosen_rest else (rec.avg_cost_est if rec else None)
                ),
                max_duration_min=rec.max_duration_min if rec else None,
                approved_count=approved_count,
                total_members=sum(1 for p in participants if p.status != "withdrawn"),
                nav_url=nav_links.get("amap"),
            )

        return {
            "id": str(gathering.id),
            "share_code": gathering.share_code,
            "title": gathering.title,
            "mode": gathering.mode,
            "status": gathering.status,
            "is_demo": gathering.is_demo,
            "city": gathering.city,
            "revision": gathering.revision,
            "is_stale": bool(snapshot.is_stale) if snapshot else False,
            "target_time": ensure_tz(gathering.target_time).isoformat(),
            "strict_arrival_time": bool(gathering.strict_arrival_time),
            "dining_duration_min": gathering.dining_duration_min,
            "cuisine_keywords": gathering.cuisine_keywords,
            "strategy": gathering.strategy,
            "locked_restaurant_id": (
                str(gathering.locked_restaurant_id) if gathering.locked_restaurant_id else None
            ),
            "confirmed_restaurant_id": (
                str(gathering.confirmed_restaurant_id)
                if gathering.confirmed_restaurant_id
                else None
            ),
            "confirmed_time": (
                ensure_tz(gathering.confirmed_time).isoformat()
                if gathering.confirmed_time
                else None
            ),
            "confirmed_message": gathering.confirmed_message,
            "group_message_draft": group_draft,
            "final_notice_draft": final_notice_draft,
            "recent_changes": list(gathering.activity_log or []),
            "invite_enabled": gathering.invite_enabled,
            "participants": members_payload,
            "decision": decision.model_dump(mode="json") if decision else None,
            "navigation_links": nav_links,
            "estimate_disclaimer": (
                "预计人均与预计到达时间均为估算值，不保证实际消费、准点到达或到店有座。"
            ),
        }

    def _check_expected_fields(
        self, gathering: Gathering, req: RecomputeRequest
    ) -> list[str]:
        """Field-level CAS: reject only when a field being updated differs from expected value."""
        if not req.expected_fields:
            return []
        conflicts: list[str] = []
        current_map: dict[str, Any] = {
            "strategy": gathering.strategy,
            "prioritize_member_id": (
                str(gathering.prioritize_member_id) if gathering.prioritize_member_id else None
            ),
            "locked_restaurant_id": (
                str(gathering.locked_restaurant_id) if gathering.locked_restaurant_id else None
            ),
            "target_time": ensure_tz(gathering.target_time).isoformat(),
            "strict_arrival_time": bool(gathering.strict_arrival_time),
            "cuisine_keywords": list(gathering.cuisine_keywords or []),
        }
        updating_fields: set[str] = set()
        if req.strategy is not None:
            updating_fields.add("strategy")
        if req.prioritize_member_id is not None:
            updating_fields.add("prioritize_member_id")
        if req.unlock_restaurant or req.locked_restaurant_id is not None:
            updating_fields.add("locked_restaurant_id")
        if req.target_time is not None:
            updating_fields.add("target_time")
        if req.strict_arrival_time is not None:
            updating_fields.add("strict_arrival_time")
        if req.cuisine_keywords is not None:
            updating_fields.add("cuisine_keywords")

        for field, expected_val in req.expected_fields.items():
            if field not in updating_fields or field not in current_map:
                continue
            cur_val = current_map[field]
            if field == "target_time" and isinstance(expected_val, str):
                try:
                    if ensure_tz(datetime.fromisoformat(expected_val)) != ensure_tz(
                        gathering.target_time
                    ):
                        conflicts.append(field)
                except ValueError:
                    conflicts.append(field)
            elif cur_val != expected_val:
                conflicts.append(field)
        return conflicts

    async def recompute(
        self,
        session: AsyncSession,
        gathering: Gathering,
        req: RecomputeRequest,
    ) -> DecisionSnapshot:
        use_field_cas = req.expected_fields is not None and req.expected_revision is None
        if use_field_cas:
            conflicts = self._check_expected_fields(gathering, req)
            if conflicts:
                raise RevisionConflictError(
                    "部分公共条件已被他人修改，请确认最新状态后再试",
                    details={"conflict_fields": conflicts},
                )
            await self.bump_revision(session, gathering, None, atomic_only=True)
        else:
            await self.bump_revision(session, gathering, req.expected_revision)

        change_notes: list[str] = []
        if req.strategy is not None:
            gathering.strategy = req.strategy.value
            strategy_label = {
                "minimax": "最远的人最短",
                "min_total": "大家合计最短",
                "prioritize_member": "优先照顾指定成员",
            }.get(req.strategy.value, req.strategy.value)
            change_notes.append(f"排序改为「{strategy_label}」")
        if req.prioritize_member_id is not None:
            gathering.prioritize_member_id = uuid.UUID(req.prioritize_member_id)
        if req.unlock_restaurant:
            gathering.locked_restaurant_id = None
            change_notes.append("解除了锁店")
        elif req.locked_restaurant_id is not None:
            gathering.locked_restaurant_id = uuid.UUID(req.locked_restaurant_id)
            change_notes.append("锁定了备选餐厅")
        if req.target_time is not None:
            gathering.target_time = ensure_tz(req.target_time)
            gathering.strict_arrival_time = (
                req.strict_arrival_time if req.strict_arrival_time is not None else True
            )
            change_notes.append(
                f"开饭时间调为 {gathering.target_time.strftime('%H:%M')}"
            )
        elif req.strict_arrival_time is not None:
            gathering.strict_arrival_time = req.strict_arrival_time
        if req.cuisine_keywords is not None:
            gathering.cuisine_keywords = req.cuisine_keywords
            change_notes.append("更新了菜系偏好")

        if change_notes:
            append_activity(
                gathering,
                actor_label="发起人",
                action="recompute",
                summary=f"发起人{'，'.join(change_notes)}",
            )

        snapshot = await self.compute_and_persist_snapshot(session, gathering, refresh_routes=False)
        await record_event(
            session,
            "constraints_changed",
            is_demo=gathering.is_demo,
            gathering_id=gathering.id,
            metadata={"source": "recompute", "revision": gathering.revision},
        )
        await record_event(
            session,
            "recompute_resolved",
            is_demo=gathering.is_demo,
            gathering_id=gathering.id,
            metadata={"outcome_type": snapshot.outcome_type},
        )
        await session.commit()
        await self._event_bus.publish(
            str(gathering.id),
            BusEvent(
                event_type="snapshot_updated",
                payload={"revision": gathering.revision, "outcome_type": snapshot.outcome_type},
                revision=gathering.revision,
            ),
        )
        return snapshot

    async def add_or_update_restaurant(
        self,
        session: AsyncSession,
        gathering: Gathering,
        req: ManualRestaurantRequest,
    ) -> DecisionSnapshot:
        await self.bump_revision(session, gathering, req.expected_revision)
        refresh_routes = False

        if req.restaurant_id:
            rest = (
                await session.execute(
                    select(CandidateRestaurant).where(
                        CandidateRestaurant.id == uuid.UUID(req.restaurant_id),
                        CandidateRestaurant.gathering_id == gathering.id,
                    )
                )
            ).scalar_one_or_none()
            if rest is None:
                raise NotFoundError("未找到要补全的候选餐厅")
            if req.avg_cost_est is not None:
                rest.avg_cost_est = req.avg_cost_est
                rest.cost_source = "host_provided"
            if req.open_hours_raw is not None:
                rest.open_hours_raw = req.open_hours_raw
                rest.open_hours_source = "host_provided"
            rest.data_quality = _make_data_quality(rest.avg_cost_est, rest.open_hours_raw)
        elif req.search_by_name:
            found = await self._providers.location.search_restaurant_by_name(
                gathering.city, req.search_by_name
            )
            if not found:
                raise NotFoundError(f"未检索到「{req.search_by_name}」，请尝试手动填写")
            model = _external_to_model(gathering.id, found[0])
            if req.avg_cost_est is not None:
                model.avg_cost_est = req.avg_cost_est
                model.cost_source = "host_provided"
            if req.open_hours_raw is not None:
                model.open_hours_raw = req.open_hours_raw
                model.open_hours_source = "host_provided"
            model.data_quality = _make_data_quality(model.avg_cost_est, model.open_hours_raw)
            session.add(model)
            await session.flush()
            refresh_routes = True
        elif req.name:
            model = CandidateRestaurant(
                gathering_id=gathering.id,
                poi_id=f"manual_{uuid.uuid4().hex[:10]}",
                source="host_provided",
                name=req.name.strip(),
                address=req.address,
                near_station=req.near_station,
                coord_lng=req.coord_lng,
                coord_lat=req.coord_lat,
                avg_cost_est=req.avg_cost_est,
                cost_source="host_provided",
                open_hours_raw=req.open_hours_raw,
                open_hours_source="host_provided",
                cuisine=req.cuisine,
                tags=req.tags,
                metro_distance_m=req.metro_distance_m,
                data_quality=_make_data_quality(req.avg_cost_est, req.open_hours_raw),
            )
            session.add(model)
            await session.flush()
            refresh_routes = True
        else:
            raise ValidationDomainError("请提供 restaurant_id、search_by_name 或 name")

        snapshot = await self.compute_and_persist_snapshot(
            session, gathering, refresh_routes=refresh_routes
        )
        await session.commit()
        return snapshot

    async def batch_import_restaurants(
        self,
        session: AsyncSession,
        gathering: Gathering,
        req: BatchImportRequest,
    ) -> tuple[DecisionSnapshot, list[str]]:
        existing_names = {
            r.name.strip().lower()
            for r in (
                await session.execute(
                    select(CandidateRestaurant).where(
                        CandidateRestaurant.gathering_id == gathering.id
                    )
                )
            ).scalars()
        }
        # Release any read transaction and resolve external POI lookups before bumping revision.
        await session.commit()

        pending_models: list[CandidateRestaurant] = []
        imported_names: list[str] = []
        for item in req.items[:5]:
            clean_name = item.name.strip()
            if not clean_name or clean_name.lower() in existing_names:
                continue
            model: CandidateRestaurant | None = None
            if item.coord_lng is not None and item.coord_lat is not None:
                model = CandidateRestaurant(
                    gathering_id=gathering.id,
                    poi_id=f"paste_{uuid.uuid4().hex[:10]}",
                    source="host_provided",
                    name=clean_name,
                    address=item.area_hint or "",
                    near_station=item.area_hint or "",
                    coord_lng=item.coord_lng,
                    coord_lat=item.coord_lat,
                    avg_cost_est=item.avg_cost_hint,
                    cost_source="host_provided" if item.avg_cost_hint is not None else "unknown",
                    open_hours_raw=None,
                    open_hours_source="unknown",
                    cuisine="备选导入",
                    tags=["备选导入"],
                    data_quality=_make_data_quality(item.avg_cost_hint, None),
                )
            else:
                found = await self._providers.location.search_restaurant_by_name(
                    gathering.city, clean_name
                )
                if found:
                    model = _external_to_model(gathering.id, found[0])
                    if item.avg_cost_hint is not None:
                        model.avg_cost_est = item.avg_cost_hint
                        model.cost_source = "host_provided"
                    model.data_quality = _make_data_quality(
                        model.avg_cost_est, model.open_hours_raw
                    )
            if model is not None:
                pending_models.append(model)
                existing_names.add(model.name.strip().lower())
                imported_names.append(model.name)

        if not imported_names:
            raise ValidationDomainError("没有新增可导入的餐厅（可能已存在或未匹配到）")

        await self.bump_revision(
            session, gathering, req.expected_revision, atomic_only=(req.expected_revision is None)
        )
        session.add_all(pending_models)
        await session.flush()
        append_activity(
            gathering,
            actor_label="发起人",
            action="batch_import",
            summary=f"从粘贴口令导入了 {len(imported_names)} 家备选店",
        )
        snapshot = await self.compute_and_persist_snapshot(
            session, gathering, refresh_routes=True
        )
        await session.commit()
        await self._event_bus.publish(
            str(gathering.id),
            BusEvent(
                event_type="snapshot_updated",
                payload={"revision": gathering.revision, "outcome_type": snapshot.outcome_type},
                revision=gathering.revision,
            ),
        )
        return snapshot, imported_names

    async def apply_chat_patch(
        self,
        session: AsyncSession,
        gathering: Gathering,
        message: str,
        expected_revision: int | None = None,
    ) -> dict[str, Any]:
        participants = list(
            (
                await session.execute(
                    select(Participant).where(Participant.gathering_id == gathering.id)
                )
            ).scalars()
        )
        context = {
            "title": gathering.title,
            "target_time": ensure_tz(gathering.target_time).isoformat(),
            "strategy": gathering.strategy,
            "members": [p.display_name for p in participants],
        }
        outcome = await self._agent.extract_patch(message, context)
        if not outcome.used_llm or outcome.patch is None:
            return {
                "applied": False,
                "used_llm": False,
                "fallback_to_form": True,
                "message": outcome.message,
                "clarification_needed": [],
            }

        patch = outcome.patch
        if (
            patch.clarification_needed
            and not patch.participant_patches
            and not (
                patch.gathering_patch.target_time
                or patch.gathering_patch.strategy
                or patch.gathering_patch.locked_restaurant_id
                or patch.gathering_patch.unlock_restaurant
            )
        ):
            return {
                "applied": False,
                "used_llm": True,
                "fallback_to_form": False,
                "message": outcome.message,
                "clarification_needed": patch.clarification_needed,
            }

        await self.bump_revision(session, gathering, expected_revision)
        gp = patch.gathering_patch
        if gp.target_time is not None:
            gathering.target_time = ensure_tz(gp.target_time)
        if gp.cuisine_keywords is not None:
            gathering.cuisine_keywords = gp.cuisine_keywords
        if gp.strategy is not None:
            gathering.strategy = gp.strategy.value
        if gp.unlock_restaurant:
            gathering.locked_restaurant_id = None
        elif gp.locked_restaurant_id is not None:
            gathering.locked_restaurant_id = uuid.UUID(gp.locked_restaurant_id)

        by_name = {p.display_name: p for p in participants}
        refresh_routes = False
        for mp in patch.participant_patches:
            target = by_name.get(mp.participant_ref)
            if target is None:
                continue
            if mp.earliest_departure_at is not None:
                target.earliest_departure_at = ensure_tz(mp.earliest_departure_at)
            if mp.travel_mode is not None:
                target.travel_mode = mp.travel_mode.value
                refresh_routes = True
            if mp.budget_max is not None:
                target.budget_max_encrypted = self._encryptor.encrypt_str(str(mp.budget_max))
                target.budget_level = (
                    mp.budget_level.value if mp.budget_level else ConstraintLevel.MUST.value
                )
            elif mp.budget_level is not None:
                target.budget_level = mp.budget_level.value
            if mp.dietary_add:
                merged = list(dict.fromkeys([*(target.dietary_tags or []), *mp.dietary_add]))
                target.dietary_tags = merged
            if mp.status is not None:
                target.status = mp.status

        snapshot = await self.compute_and_persist_snapshot(
            session, gathering, refresh_routes=refresh_routes
        )
        await record_event(
            session,
            "constraints_changed",
            is_demo=gathering.is_demo,
            gathering_id=gathering.id,
            metadata={"source": "chat", "revision": gathering.revision},
        )
        await record_event(
            session,
            "recompute_resolved",
            is_demo=gathering.is_demo,
            gathering_id=gathering.id,
            metadata={"outcome_type": snapshot.outcome_type},
        )
        await session.commit()
        return {
            "applied": True,
            "used_llm": True,
            "fallback_to_form": False,
            "message": outcome.message,
            "clarification_needed": patch.clarification_needed,
            "revision": gathering.revision,
        }

    async def confirm(
        self,
        session: AsyncSession,
        gathering: Gathering,
        req: ConfirmGatheringRequest,
    ) -> dict[str, Any]:
        snapshot = await self.get_latest_snapshot(session, gathering.id)
        if snapshot is None:
            raise ValidationDomainError("尚无可供确认的方案快照")
        decision = DecisionResult.model_validate(snapshot.result_payload)
        confirmed_time = ensure_tz(req.confirmed_time or gathering.target_time)
        template_msg = render_group_message(
            decision,
            target_time=ensure_tz(gathering.target_time),
            selected_option_key=req.selected_option_key,
        )
        final_msg = template_msg
        if req.message_override and req.message_override.strip():
            check = self._verifier.verify(
                req.message_override.strip(),
                decision,
                target_time=ensure_tz(gathering.target_time),
                require_consultation=True,
            )
            if check.passed:
                final_msg = req.message_override.strip()

        gathering.confirmed_restaurant_id = uuid.UUID(req.restaurant_id)
        gathering.confirmed_time = confirmed_time
        gathering.confirmed_message = final_msg
        gathering.status = "confirmed"

        rest = (
            await session.execute(
                select(CandidateRestaurant).where(
                    CandidateRestaurant.id == gathering.confirmed_restaurant_id
                )
            )
        ).scalar_one_or_none()
        votes = list(
            (await session.execute(select(Vote).where(Vote.snapshot_id == snapshot.id))).scalars()
        )
        approved_count = sum(1 for v in votes if v.stance in {"approve", "acceptable"})
        participants = list(
            (
                await session.execute(
                    select(Participant).where(Participant.gathering_id == gathering.id)
                )
            ).scalars()
        )
        total_active = sum(1 for p in participants if p.status != "withdrawn")
        nav_links = (
            build_navigation_links(rest.name, rest.coord_lng, rest.coord_lat) if rest else {}
        )
        rec = decision.recommended
        final_notice = render_final_notice(
            target_time=confirmed_time,
            restaurant_name=rest.name if rest else (rec.name if rec else "已选餐厅"),
            near_station=rest.near_station if rest else (rec.near_station if rec else ""),
            avg_cost_est=rest.avg_cost_est if rest else (rec.avg_cost_est if rec else None),
            max_duration_min=rec.max_duration_min if rec else None,
            approved_count=approved_count,
            total_members=total_active,
            nav_url=nav_links.get("amap"),
        )
        rest_label = rest.name if rest else "已选餐厅"
        append_activity(
            gathering,
            actor_label="发起人",
            action="confirmed",
            summary=f"定案在「{rest_label}」（{confirmed_time.strftime('%H:%M')}）",
        )
        await record_event(
            session,
            "proposal_confirmed",
            is_demo=gathering.is_demo,
            gathering_id=gathering.id,
            host_key=gathering.host_secret_hash[:16],
            metadata={"selected_option_key": req.selected_option_key},
        )
        await session.commit()
        return {
            "status": gathering.status,
            "confirmed_restaurant_id": str(gathering.confirmed_restaurant_id),
            "confirmed_time": confirmed_time.isoformat(),
            "group_message": final_msg,
            "final_notice": final_notice,
        }
