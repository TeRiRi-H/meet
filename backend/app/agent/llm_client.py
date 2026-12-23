import json
from typing import Any

import httpx

from app.core.exceptions import ExternalProviderError
from app.core.logging import get_logger

logger = get_logger(__name__)


class OpenAICompatibleClient:
    """Thin async client for OpenAI-compatible Chat Completions endpoints."""

    def __init__(
        self,
        base_url: str | None,
        api_key: str | None,
        model: str = "deepseek-chat",
        *,
        timeout_seconds: float = 12.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = (base_url or "").rstrip("/")
        self._api_key = (api_key or "").strip()
        self._model = model
        self._timeout = timeout_seconds
        self._client = client

    @property
    def is_configured(self) -> bool:
        return bool(self._base_url and self._api_key)

    async def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.1,
    ) -> dict[str, Any]:
        if not self.is_configured:
            raise ExternalProviderError(message="LLM 接口未配置")
        endpoint = f"{self._base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._model,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                data = await self._post_json(endpoint, headers, payload)
                content = str(data["choices"][0]["message"]["content"]).strip()
                if content.startswith("```"):
                    content = content.strip("`").removeprefix("json").strip()
                parsed = json.loads(content)
                if not isinstance(parsed, dict):
                    raise ValueError("LLM output must be a JSON object")
                return parsed
            except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as err:
                last_error = err
                logger.warning("llm_call_attempt_failed", extra={"attempt": attempt + 1})
        raise ExternalProviderError(message="智能解析暂时不可用") from last_error

    async def _post_json(
        self,
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        if self._client is not None:
            resp = await self._client.post(
                url, headers=headers, json=payload, timeout=self._timeout
            )
            resp.raise_for_status()
            return dict(resp.json())
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            return dict(resp.json())
