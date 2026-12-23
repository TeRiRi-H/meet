import json

from pydantic import ValidationError

from app.agent.llm_client import OpenAICompatibleClient
from app.agent.schemas import ChatPatchOutcome, StatePatch
from app.core.exceptions import ExternalProviderError

_SYSTEM_PROMPT = """你是「碰个面」聚餐决策助手的语义抽取器。
你的唯一职责是将用户的自然语言指令抽取为严格符合 JSON Schema 的增量 StatePatch。
规则：
1. 只填写用户明确提及要修改的字段，未提及的字段一律置 null 或空列表；
2. 严禁自行计算或编造路线耗时、餐厅人均价格或最终推荐；
3. 如果关键条件含糊到影响决策（例如“晚一点”但没说多久），放入 clarification_needed，最多 2 条；
4. 必须输出如下 JSON 字段：
   intent, summary_for_user, gathering_patch, participant_patches, clarification_needed。
"""


class AgentPatcher:
    """Extracts incremental StatePatch JSON from natural language with graceful fallback."""

    def __init__(self, llm_client: OpenAICompatibleClient) -> None:
        self._llm = llm_client

    async def extract_patch(
        self,
        user_message: str,
        context_summary: dict[str, object],
    ) -> ChatPatchOutcome:
        if not self._llm.is_configured:
            return ChatPatchOutcome(
                used_llm=False,
                fallback_to_form=True,
                message="智能解析暂不可用，请直接使用工作台表单调整",
            )
        user_prompt = (
            f"当前聚会上下文：\n{json.dumps(context_summary, ensure_ascii=False)}\n\n"
            f"用户新指令：{user_message}"
        )
        try:
            raw = await self._llm.complete_json(_SYSTEM_PROMPT, user_prompt, temperature=0.1)
            patch = StatePatch.model_validate(raw)
        except (ExternalProviderError, ValidationError):
            return ChatPatchOutcome(
                used_llm=False,
                fallback_to_form=True,
                message="智能解析暂不可用，请直接使用工作台表单调整",
            )
        limited_questions = patch.clarification_needed[:2]
        patch = patch.model_copy(update={"clarification_needed": limited_questions})
        return ChatPatchOutcome(
            used_llm=True,
            fallback_to_form=False,
            message=patch.summary_for_user or "已解析本次修改指令。",
            patch=patch,
        )
