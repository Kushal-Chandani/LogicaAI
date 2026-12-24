"""Model calls with exact-request caching, usage recording and cost calculation."""

import hashlib
import json
import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from app.llm import ProviderConfig, chat_completion, token_usage
from app.supabase_repo import SupabaseRepository

logger = logging.getLogger(__name__)

CACHE_TTL = timedelta(hours=24)
MILLION = Decimal(1_000_000)


def request_hash(config: ProviderConfig, body: dict[str, Any]) -> str:
    request = {"provider": config.provider, "base_url": config.base_url, "body": body}
    return hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()


def cost_usd(completion: dict[str, Any], provider: str, price: dict[str, Any] | None) -> Decimal | None:
    """Cost of a completion, or None when the price is unknown."""
    if provider == "openrouter":
        # OpenRouter reports what it actually charged.
        reported = (completion.get("usage") or {}).get("cost")
        if isinstance(reported, int | float) and not isinstance(reported, bool) and 0 <= reported < 100_000:
            return Decimal(str(reported))
    if price is None or not isinstance(completion.get("usage"), dict):
        return None
    usage = token_usage(completion)
    input_price = Decimal(str(price["input_price"]))
    cached_price = input_price if price["cached_price"] is None else Decimal(str(price["cached_price"]))
    return (
        (usage["input_tokens"] - usage["cached_tokens"]) * input_price
        + usage["cached_tokens"] * cached_price
        + usage["output_tokens"] * Decimal(str(price["output_price"]))
    ) / MILLION


class Completions:
    """Model calls of one user. Bookkeeping problems are logged and never fail a call."""

    def __init__(
        self,
        repo: SupabaseRepository,
        config: ProviderConfig,
        user_id: str,
        run_id: str,
        thread_id: str | None = None,
    ) -> None:
        self.repo = repo
        self.config = config
        self.user_id = user_id
        self.run_id = run_id
        self.thread_id = thread_id

    async def complete(self, body: dict[str, Any]) -> dict[str, Any]:
        return await self.cached(body) or await self.fresh(body)

    async def cached(self, body: dict[str, Any]) -> dict[str, Any] | None:
        since = datetime.now(UTC) - CACHE_TTL
        try:
            response = await self.repo.get_cached_response(self.user_id, request_hash(self.config, body), since)
        except Exception:
            logger.exception("Could not read the response cache")
            return None
        if response is not None:
            await self._record(body["model"], token_usage({}), Decimal(0), cache_hit=True)
        return response

    async def fresh(self, body: dict[str, Any]) -> dict[str, Any]:
        completion = await chat_completion(self.config, body)
        try:
            await self.repo.save_cached_response(
                self.user_id, request_hash(self.config, body), completion, datetime.now(UTC), CACHE_TTL
            )
        except Exception:
            logger.exception("Could not write the response cache")
        try:
            price = await self.repo.get_price(self.user_id, self.config.provider, body["model"])
        except Exception:
            logger.exception("Could not read the model price")
            price = None
        cost = cost_usd(completion, self.config.provider, price)
        await self._record(body["model"], token_usage(completion), cost, cache_hit=False)
        return completion

    async def _record(self, model: str, usage: dict[str, int], cost: Decimal | None, cache_hit: bool) -> None:
        try:
            await self.repo.add_usage(
                {
                    "user_id": self.user_id,
                    "thread_id": self.thread_id,
                    "run_id": self.run_id,
                    "provider": self.config.provider,
                    "model": model,
                    **usage,
                    "cost_usd": None if cost is None else f"{cost:.10f}",
                    "cache_hit": cache_hit,
                }
            )
        except Exception:
            logger.exception("Could not record usage for run %s", self.run_id)
