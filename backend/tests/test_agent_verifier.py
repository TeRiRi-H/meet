import json

import httpx

from app.agent.fact_verifier import FactVerifier
from app.agent.llm_client import OpenAICompatibleClient
from app.agent.patcher import AgentPatcher
from app.agent.templates import render_group_message
from app.engine.conflict_resolver import evaluate_gathering
from app.engine.demo_data import DEMO_TARGET_TIME, build_demo_engine_input


async def test_agent_patcher_extracts_incremental_patch_and_caps_questions() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "intent": "update_constraints",
                                    "summary_for_user": "仅更新了阿哲的出发时间，其他条件不变。",
                                    "gathering_patch": {},
                                    "participant_patches": [
                                        {
                                            "participant_ref": "阿哲",
                                            "earliest_departure_at": "2026-12-25T18:40:00+08:00",
                                        }
                                    ],
                                    "clarification_needed": ["问题1", "问题2", "问题3"],
                                },
                                ensure_ascii=False,
                            )
                        }
                    }
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        llm = OpenAICompatibleClient(
            "https://llm.example.com/v1", "fake-key", "deepseek-chat", client=client
        )
        patcher = AgentPatcher(llm)
        outcome = await patcher.extract_patch(
            "阿哲要晚半小时走", {"members": ["我", "小满", "阿哲"]}
        )

    assert outcome.used_llm is True
    assert outcome.fallback_to_form is False
    assert outcome.patch is not None
    assert len(outcome.patch.participant_patches) == 1
    assert outcome.patch.participant_patches[0].participant_ref == "阿哲"
    assert len(outcome.patch.clarification_needed) == 2


async def test_agent_patcher_graceful_fallback_without_key_or_on_timeout() -> None:
    unconfigured = AgentPatcher(OpenAICompatibleClient(None, None))
    res = await unconfigured.extract_patch("阿哲晚点走", {})
    assert res.used_llm is False
    assert res.fallback_to_form is True
    assert "工作台表单" in res.message

    def timeout_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout")

    async with httpx.AsyncClient(transport=httpx.MockTransport(timeout_handler)) as client:
        llm = OpenAICompatibleClient("https://llm.example.com/v1", "key", client=client)
        res2 = await AgentPatcher(llm).extract_patch("阿哲晚点走", {})
    assert res2.used_llm is False
    assert res2.fallback_to_form is True


def test_fact_verifier_and_golden_group_message() -> None:
    decision = evaluate_gathering(
        build_demo_engine_input(azhe_delayed=True, xiaoman_budget_cap=True)
    )
    msg = render_group_message(
        decision,
        target_time=DEMO_TARGET_TIME,
        selected_option_key="keep_budget",
        weekday_label="周五",
    )
    assert msg == (
        "周五咱们约在西桥站 A 口附近的青禾砂锅吧！"
        "人均大约 72 元，最远的路程 34 分钟。"
        "咱们晚 5 分钟，19:05 见，大家看行吗？"
    )

    verifier = FactVerifier()
    assert verifier.verify(msg, decision, target_time=DEMO_TARGET_TIME).passed is True

    hallucinated_money = msg.replace("72 元", "58 元")
    r1 = verifier.verify(hallucinated_money, decision, target_time=DEMO_TARGET_TIME)
    assert r1.passed is False
    assert any("58 元" in item for item in r1.violations)

    hallucinated_min = msg.replace("34 分钟", "12 分钟")
    r2 = verifier.verify(hallucinated_min, decision, target_time=DEMO_TARGET_TIME)
    assert r2.passed is False

    no_consult = msg.replace("，大家看行吗？", "。")
    r3 = verifier.verify(no_consult, decision, target_time=DEMO_TARGET_TIME)
    assert r3.passed is False
    assert any("征询" in item for item in r3.violations)
