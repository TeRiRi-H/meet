import hashlib

from fastapi import APIRouter, Request

from app.agent.templates import render_final_notice, render_group_message
from app.engine.conflict_resolver import evaluate_gathering
from app.engine.demo_data import DEMO_TARGET_TIME, build_demo_engine_input
from app.engine.types import OpenWindow, RestaurantInput, RouteInput, TravelMode
from app.schemas.gathering import DemoImportTextRequest, DemoResponse, DemoStepRequest
from app.services.export import build_navigation_links
from app.services.text_import import parse_restaurant_text

router = APIRouter(prefix="/api/v1/demo", tags=["demo"])


def _build_demo_response(
    req: DemoStepRequest,
    *,
    extra_restaurants: list[RestaurantInput] | None = None,
    extra_routes: list[RouteInput] | None = None,
    imported_names: list[str] | None = None,
) -> DemoResponse:
    inp = build_demo_engine_input(
        azhe_delayed=req.azhe_delayed,
        xiaoman_budget_cap=req.xiaoman_budget_cap,
        strategy=req.strategy,
        prioritize_member_id=req.prioritize_member_id,
        locked_restaurant_id=req.locked_restaurant_id,
        privacy_mode=req.privacy_mode,
    )
    if extra_restaurants:
        inp = inp.model_copy(
            update={
                "restaurants": [*inp.restaurants, *extra_restaurants],
                "routes": [*inp.routes, *(extra_routes or [])],
            }
        )
    decision = evaluate_gathering(inp)
    message = render_group_message(
        decision,
        target_time=DEMO_TARGET_TIME,
        selected_option_key=req.selected_option_key,
        weekday_label="周五",
    )
    nav_name = "巷里小馆"
    near_station = "中心站 C 口"
    avg_cost = None
    max_dur = None
    if req.selected_option_key and decision.conflict_options:
        chosen = next(
            (o for o in decision.conflict_options if o.option_key == req.selected_option_key),
            None,
        )
        if chosen:
            nav_name = chosen.restaurant_name
            near_station = chosen.near_station
            avg_cost = chosen.avg_cost_est
            max_dur = chosen.max_duration_min
    elif decision.recommended:
        nav_name = decision.recommended.name
        near_station = decision.recommended.near_station
        avg_cost = decision.recommended.avg_cost_est
        max_dur = decision.recommended.max_duration_min

    nav_links = build_navigation_links(nav_name, None, None)
    final_notice = render_final_notice(
        target_time=DEMO_TARGET_TIME,
        restaurant_name=nav_name,
        near_station=near_station,
        avg_cost_est=avg_cost,
        max_duration_min=max_dur,
        approved_count=2 if not req.azhe_delayed else 1,
        total_members=3,
        nav_url=nav_links.get("amap"),
        weekday_label="周五",
    )

    return DemoResponse(
        target_time=DEMO_TARGET_TIME,
        azhe_delayed=req.azhe_delayed,
        xiaoman_budget_cap=req.xiaoman_budget_cap,
        decision=decision,
        group_message=message,
        final_notice=final_notice,
        navigation_links=nav_links,
        imported_names=imported_names or [],
    )


@router.get("/dinner", response_model=DemoResponse)
async def get_demo_dinner() -> DemoResponse:
    return _build_demo_response(DemoStepRequest())


@router.post("/dinner/step", response_model=DemoResponse)
async def step_demo_dinner(req: DemoStepRequest) -> DemoResponse:
    return _build_demo_response(req)


@router.post("/dinner/import-text", response_model=DemoResponse)
async def demo_import_text(req: DemoImportTextRequest, request: Request) -> DemoResponse:
    candidates, _used_llm = await parse_restaurant_text(
        req.text, getattr(request.app.state, "llm_client", None)
    )
    dinner_window = [OpenWindow(start_minute=17 * 60, end_minute=22 * 60)]
    extra_rests: list[RestaurantInput] = []
    extra_routes: list[RouteInput] = []
    names: list[str] = []
    for item in candidates:
        digest = int(hashlib.sha256(item.name.encode()).hexdigest()[:6], 16)
        rid = f"demo_paste_{digest}"
        extra_rests.append(
            RestaurantInput(
                id=rid,
                name=item.name,
                address=item.area_hint or "中心商圈示例路",
                near_station=item.area_hint or "中心站",
                avg_cost_est=(
                    item.avg_cost_hint if item.avg_cost_hint is not None else (75 + digest % 55)
                ),
                cost_source="host_provided" if item.avg_cost_hint is not None else "demo",
                open_hours_raw="17:00-22:00",
                open_windows=dinner_window,
                open_hours_source="demo",
                tags=["备选导入"],
                cuisine="备选导入",
                metro_distance_m=180 + (digest % 280),
                source="host_provided",
            )
        )
        # Deterministic realistic route durations for the 3 demo participants.
        for mid, base, span in (("m_me", 18, 16), ("m_xiaoman", 20, 14), ("m_azhe", 16, 22)):
            extra_routes.append(
                RouteInput(
                    restaurant_id=rid,
                    member_id=mid,
                    duration_min=base + (digest % span),
                    walk_distance_m=240,
                    mode=TravelMode.TRANSIT,
                    source="demo",
                )
            )
        names.append(item.name)

    step_req = DemoStepRequest(
        azhe_delayed=req.azhe_delayed,
        xiaoman_budget_cap=req.xiaoman_budget_cap,
        strategy=req.strategy,
        prioritize_member_id=req.prioritize_member_id,
        locked_restaurant_id=req.locked_restaurant_id,
        selected_option_key=req.selected_option_key,
        privacy_mode=req.privacy_mode,
    )
    return _build_demo_response(
        step_req,
        extra_restaurants=extra_rests,
        extra_routes=extra_routes,
        imported_names=names,
    )
