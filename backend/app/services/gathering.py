import uuid
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.fact_verifier import FactVerifier
from app.agent.patcher import AgentPatcher
from app.agent.templates import render_group_message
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
from app.providers.amap import select_search_centers
from app.providers.base import ExternalRestaurant, RouteResult
from app.providers.city_hubs import CityHubRegistry, Coord
from app.providers.factory import ProviderBundle
from app.schemas.gathering import (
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

    def _resolve_city_meta(self, city: str) -> tuple[str, str]:
        ds = self._city_hubs.resolve_city(city)
        if ds is not None:
            return ds.city_code, ds.adcode
        return "010", "110000"

    async def bump_revision(
        self,
        session: AsyncSession,
        gathering: Gathering,
        expected_revision: int | None = None,
    ) -> int:
        target_rev = expected_revision if expected_revision is not None else gathering.revision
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
        await session.execute(
            update(DecisionSnapshot)
            .where(
                DecisionSnapshot.gathering_id == gathering.id, DecisionSnapshot.is_stale.is_(False)
            )
            .values(is_stale=True)
        )
        gathering.revision = target_rev + 1
        return gathering.revision

    async def _discover_restaurants(
        self,
        session: AsyncSession,
        gathering: Gathering,
        participants: list[Participant],
    ) -> list[CandidateRestaurant]:
        coords: list[Coord] = []
        for p in participants:
            if p.status == "withdrawn":
                continue
            origin = _decrypt_origin(self._encryptor, p)
            if origin and "lng" in origin and "lat" in origin:
                coords.append(Coord(lng=float(origin["lng"]), lat=float(origin["lat"])))

        hot_hubs = self._city_hubs.get_hot_areas(gathering.city)
        centers = select_search_centers(coords, hot_hubs, max_centers=2)
        keyword = gathering.cuisine_keywords[0] if gathering.cuisine_keywords else None
        seen_ids: set[str] = set()
        models: list[CandidateRestaurant] = []
        for center in centers:
            found = await self._providers.location.search_restaurants(
                gathering.city, center, radius_m=2500, keywords=keyword
            )
            await record_event(
                session,
                "provider_api_called",
                is_demo=gathering.is_demo,
                gathering_id=gathering.id,
                metadata={"provider": self._providers.mode, "kind": "poi"},
            )
            for ext in found:
                if ext.poi_id in seen_ids:
                    continue
                seen_ids.add(ext.poi_id)
                model = _external_to_model(gathering.id, ext)
                session.add(model)
                models.append(model)
                if len(models) >= 8:
                    break
            if len(models) >= 8:
                break
        await session.flush()
        return models

    async def _compute_routes_for_pairs(
        self,
        session: AsyncSession,
        gathering: Gathering,
        participants: list[Participant],
        restaurants: list[CandidateRestaurant],
    ) -> None:
        city_code, _ = self._resolve_city_meta(gathering.city)
        active = [p for p in participants if p.status != "withdrawn"]
        for rest in restaurants[:8]:
            if rest.coord_lng is None or rest.coord_lat is None:
                continue
            dest = Coord(lng=rest.coord_lng, lat=rest.coord_lat)
            for p in active:
                existing = (
                    await session.execute(
                        select(RouteEstimate).where(
                            RouteEstimate.gathering_id == gathering.id,
                            RouteEstimate.restaurant_id == rest.id,
                            RouteEstimate.participant_id == p.id,
                            RouteEstimate.mode == p.travel_mode,
                        )
                    )
                ).scalar_one_or_none()
                if existing is not None:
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
                session.add(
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
        if not restaurants and participants:
            restaurants = await self._discover_restaurants(session, gathering, participants)
        if (
            refresh_routes
            or not (
                await session.execute(
                    select(RouteEstimate.id)
                    .where(RouteEstimate.gathering_id == gathering.id)
                    .limit(1)
                )
            ).first()
        ):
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
        gathering = Gathering(
            share_code=share_code,
            host_secret_hash=hash_token(raw_host_secret),
            mode=req.mode,
            status="active",
            is_demo=req.is_demo,
            revision=1,
            title=req.title,
            city=req.city.lower(),
            target_time=ensure_tz(req.target_time),
            dining_duration_min=req.dining_duration_min,
            cuisine_keywords=req.cuisine_keywords,
            strategy=req.strategy.value,
        )
        session.add(gathering)
        await session.flush()

        for item in req.participants:
            budget_cipher = (
                self._encryptor.encrypt_str(str(item.budget_max))
                if item.budget_max is not None
                else None
            )
            note_cipher = (
                self._encryptor.encrypt_str(item.private_note) if item.private_note else None
            )
            session.add(
                Participant(
                    gathering_id=gathering.id,
                    display_name=item.display_name,
                    role=item.role,
                    status="ready",
                    origin_encrypted=self._encryptor.encrypt_json(item.origin.model_dump()),
                    budget_max_encrypted=budget_cipher,
                    budget_level=item.budget_level.value,
                    private_note_encrypted=note_cipher,
                    earliest_departure_at=ensure_tz(item.earliest_departure_at),
                    travel_mode=item.travel_mode.value,
                    dietary_tags=item.dietary_tags,
                    dietary_level=item.dietary_level.value,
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
                    "private_note": _decrypt_note(self._encryptor, p),
                }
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
            "invite_enabled": gathering.invite_enabled,
            "participants": members_payload,
            "decision": decision.model_dump(mode="json") if decision else None,
            "navigation_links": nav_links,
            "estimate_disclaimer": (
                "预计人均与预计到达时间均为估算值，不保证实际消费、准点到达或到店有座。"
            ),
        }

    async def recompute(
        self,
        session: AsyncSession,
        gathering: Gathering,
        req: RecomputeRequest,
    ) -> DecisionSnapshot:
        await self.bump_revision(session, gathering, req.expected_revision)
        if req.strategy is not None:
            gathering.strategy = req.strategy.value
        if req.prioritize_member_id is not None:
            gathering.prioritize_member_id = uuid.UUID(req.prioritize_member_id)
        if req.unlock_restaurant:
            gathering.locked_restaurant_id = None
        elif req.locked_restaurant_id is not None:
            gathering.locked_restaurant_id = uuid.UUID(req.locked_restaurant_id)
        if req.target_time is not None:
            gathering.target_time = ensure_tz(req.target_time)
        if req.cuisine_keywords is not None:
            gathering.cuisine_keywords = req.cuisine_keywords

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
        }
