from datetime import datetime, timezone
from typing import Any

from app.config import get_settings
from app.llm.openrouter_client import (
    BUDGET_MODELS,
    FREE_MODELS,
    PREMIUM_MODELS,
    ModelUnavailableError,
    OpenRouterClient,
    RateLimitError,
)
from app.utils import redis_client

TASK_MODEL_MAPPING: dict[str, str] = {
    "swarm": "free",
    "parsing": "free",
    "analyst": "budget",
    "debate": "budget",
    "risk": "budget",
    "trader": "premium",
}

TIER_MODELS: dict[str, list[str]] = {
    "free": FREE_MODELS,
    "budget": BUDGET_MODELS,
    "premium": PREMIUM_MODELS,
}

TIER_ORDER = ["free", "budget", "premium"]


class LLMRouter:
    def __init__(self) -> None:
        self._client = OpenRouterClient()
        self._settings = get_settings()

    async def route(
        self,
        task_type: str,
        messages: list[dict[str, str]],
        **kwargs: Any,
    ) -> str:
        if await self.is_budget_exceeded():
            tier = "free"
        else:
            tier = TASK_MODEL_MAPPING.get(task_type, "free")

        tier_index = TIER_ORDER.index(tier)

        # Try the assigned tier first, then fall back upward through tiers
        for current_tier in TIER_ORDER[tier_index:]:
            models = TIER_MODELS[current_tier]
            for model in models:
                try:
                    return await self._client.chat_completion(model, messages, **kwargs)
                except (RateLimitError, ModelUnavailableError):
                    continue
                except Exception:
                    # Non-recoverable error on this model — try the next
                    continue

        raise RuntimeError(
            f"All models exhausted for task_type='{task_type}'. No response could be obtained."
        )

    async def get_daily_usage(self) -> dict[str, float]:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        redis_key = f"llm_usage:{today}"
        raw = await redis_client.hgetall(redis_key)

        usage: dict[str, float] = {}
        for model, cost_str in raw.items():
            try:
                usage[model] = float(cost_str)
            except ValueError:
                usage[model] = 0.0
        return usage

    async def get_daily_cost_by_tier(self) -> dict[str, float]:
        usage = await self.get_daily_usage()
        tier_costs: dict[str, float] = {"free": 0.0, "budget": 0.0, "premium": 0.0}

        tier_lookup: dict[str, str] = {}
        for tier, models in TIER_MODELS.items():
            for model in models:
                tier_lookup[model] = tier

        for model, cost in usage.items():
            tier = tier_lookup.get(model, "budget")
            tier_costs[tier] = tier_costs.get(tier, 0.0) + cost

        return tier_costs

    async def is_budget_exceeded(self) -> bool:
        usage = await self.get_daily_usage()
        total_cost = sum(usage.values())
        return total_cost >= self._settings.daily_llm_budget_usd

    async def aclose(self) -> None:
        await self._client.aclose()
