from fastapi import APIRouter

from app.agent.templates import render_group_message
from app.engine.conflict_resolver import evaluate_gathering
from app.engine.demo_data import DEMO_TARGET_TIME, build_demo_engine_input
from app.schemas.gathering import DemoResponse, DemoStepRequest
from app.services.export import build_navigation_links

router = APIRouter(prefix="/api/v1/demo", tags=["demo"])


def _build_demo_response(req: DemoStepRequest) -> DemoResponse:
    inp = build_demo_engine_input(
        azhe_delayed=req.azhe_delayed,
        xiaoman_budget_cap=req.xiaoman_budget_cap,
        strategy=req.strategy,
        prioritize_member_id=req.prioritize_member_id,
        locked_restaurant_id=req.locked_restaurant_id,
        privacy_mode=req.privacy_mode,
    )
    decision = evaluate_gathering(inp)
    message = render_group_message(
        decision,
        target_time=DEMO_TARGET_TIME,
        selected_option_key=req.selected_option_key,
        weekday_label="周五",
    )
    nav_name = "巷里小馆"
    if req.selected_option_key and decision.conflict_options:
        chosen = next(
            (o for o in decision.conflict_options if o.option_key == req.selected_option_key),
            None,
        )
        if chosen:
            nav_name = chosen.restaurant_name
    elif decision.recommended:
        nav_name = decision.recommended.name

    return DemoResponse(
        target_time=DEMO_TARGET_TIME,
        azhe_delayed=req.azhe_delayed,
        xiaoman_budget_cap=req.xiaoman_budget_cap,
        decision=decision,
        group_message=message,
        navigation_links=build_navigation_links(nav_name, None, None),
    )


@router.get("/dinner", response_model=DemoResponse)
async def get_demo_dinner() -> DemoResponse:
    return _build_demo_response(DemoStepRequest())


@router.post("/dinner/step", response_model=DemoResponse)
async def step_demo_dinner(req: DemoStepRequest) -> DemoResponse:
    return _build_demo_response(req)
