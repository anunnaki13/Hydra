from datetime import datetime, timezone
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config import get_settings
from app.utils import redis_client


class RateLimitError(Exception):
    pass


class ModelUnavailableError(Exception):
    pass


FREE_MODELS = [
    "deepseek/deepseek-r1:free",
    "meta-llama/llama-3.3-70b-instruct:free",
    "qwen/qwen-2.5-72b-instruct:free",
    "google/gemini-flash-1.5-8b:free",
    "mistralai/mistral-small:free",
]

BUDGET_MODELS = [
    "google/gemini-flash-1.5",
    "deepseek/deepseek-chat",
]

PREMIUM_MODELS = [
    "anthropic/claude-haiku-4-5",
    "openai/gpt-4o-mini",
]

# Rough cost per 1k tokens (input + output blended) for budget tracking
MODEL_COST_PER_1K: dict[str, float] = {
    "deepseek/deepseek-r1:free": 0.0,
    "meta-llama/llama-3.3-70b-instruct:free": 0.0,
    "qwen/qwen-2.5-72b-instruct:free": 0.0,
    "google/gemini-flash-1.5-8b:free": 0.0,
    "mistralai/mistral-small:free": 0.0,
    "google/gemini-flash-1.5": 0.000375,
    "deepseek/deepseek-chat": 0.00028,
    "anthropic/claude-haiku-4-5": 0.00125,
    "openai/gpt-4o-mini": 0.00015,
}


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, (RateLimitError, ModelUnavailableError)):
        return False
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code not in (429, 503)
    return isinstance(exc, (httpx.TimeoutException, httpx.NetworkError))


class OpenRouterClient:
    def __init__(self) -> None:
        settings = get_settings()
        self._client = httpx.AsyncClient(
            base_url=settings.openrouter_base_url,
            headers={
                "Authorization": f"Bearer {settings.openrouter_api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://hydra-trading.local",
                "X-Title": "HYDRA Trading System",
            },
            timeout=60.0,
        )

    @retry(
        retry=retry_if_exception_type(_is_retryable),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=8),
        reraise=True,
    )
    async def chat_completion(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 2000,
    ) -> str:
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        try:
            response = await self._client.post("/chat/completions", json=payload)
        except httpx.TimeoutException as exc:
            raise httpx.TimeoutException(f"OpenRouter request timed out for model {model}") from exc

        if response.status_code == 429:
            raise RateLimitError(f"Rate limit exceeded for model {model}")
        if response.status_code == 503:
            raise ModelUnavailableError(f"Model {model} is currently unavailable")

        response.raise_for_status()

        data = response.json()
        content = data["choices"][0]["message"]["content"]
        tokens_used = data.get("usage", {}).get("total_tokens", 0)

        await self._track_usage(model, tokens_used)

        return content

    async def _track_usage(self, model: str, tokens: int) -> None:
        cost_per_1k = MODEL_COST_PER_1K.get(model, 0.001)
        cost_usd = (tokens / 1000) * cost_per_1k

        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        redis_key = f"llm_usage:{today}"

        await redis_client.hincrbyfloat(redis_key, model, cost_usd)
        # Expire after 48h so daily keys don't accumulate forever
        await redis_client.expire(redis_key, 172800)

    async def aclose(self) -> None:
        await self._client.aclose()
