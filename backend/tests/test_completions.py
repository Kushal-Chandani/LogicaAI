from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app import completions
from app.completions import Completions, cost_usd, request_hash
from app.llm import ProviderConfig, ProviderError

GROQ = ProviderConfig("groq", "https://api.groq.com/openai/v1", "key")
BODY = {"model": "llama", "messages": [{"role": "user", "content": "Hi"}]}
USAGE = {"prompt_tokens": 1000, "completion_tokens": 200, "prompt_tokens_details": {"cached_tokens": 400}}
PRICE = {"provider": "groq", "model": "llama", "input_price": 1.0, "output_price": "2.5", "cached_price": 0.1}


def test_cost_uses_separate_prices():
    # 600 * 1 + 400 * 0.1 + 200 * 2.5 = 1140 per million
    assert cost_usd({"usage": USAGE}, "groq", PRICE) == Decimal("0.00114")
    # Without a cached price: 1000 * 1 + 200 * 2.5
    assert cost_usd({"usage": USAGE}, "groq", {**PRICE, "cached_price": None}) == Decimal("0.0015")


def test_unknown_cost_is_not_zero():
    assert cost_usd({"usage": USAGE}, "groq", None) is None
    assert cost_usd({}, "groq", PRICE) is None


def test_only_openrouter_costs_are_trusted():
    completion = {"usage": {**USAGE, "cost": 0.00042}}
    assert cost_usd(completion, "openrouter", None) == Decimal("0.00042")
    assert cost_usd(completion, "custom", None) is None
    assert cost_usd({"usage": {**USAGE, "cost": -1}}, "openrouter", None) is None


def test_cache_key_covers_the_whole_request():
    other = ProviderConfig("custom", "https://other.example", "key")
    hashes = {
        request_hash(GROQ, BODY),
        request_hash(other, BODY),
        request_hash(GROQ, {**BODY, "model": "x"}),
        request_hash(GROQ, {**BODY, "temperature": 0}),
    }
    assert len(hashes) == 4
    assert request_hash(GROQ, dict(reversed(BODY.items()))) in hashes


async def test_repeated_request_is_free_and_private(repo, model):
    model.reply("one")
    model.replies[0]["usage"] = USAGE
    model.reply("two")
    repo.prices["user-1", "groq", "llama"] = PRICE

    first = await Completions(repo, GROQ, "user-1", "r1").complete(BODY)
    again = await Completions(repo, GROQ, "user-1", "r2").complete(BODY)
    other_user = await Completions(repo, GROQ, "user-2", "r3").complete(BODY)

    assert again == first
    assert other_user != first
    assert len(model.requests) == 2
    fresh, hit, _ = repo.usage
    assert (fresh["cost_usd"], fresh["input_tokens"], fresh["cache_hit"]) == ("0.0011400000", 1000, False)
    assert (hit["cost_usd"], hit["input_tokens"], hit["cache_hit"]) == ("0.0000000000", 0, True)


async def test_expired_responses_are_not_used(repo, model):
    model.reply("new")
    old = datetime.now(UTC) - completions.CACHE_TTL - timedelta(seconds=1)
    repo.cache["user-1", request_hash(GROQ, BODY)] = ({"old": True}, old)

    assert "old" not in await Completions(repo, GROQ, "user-1", "r").complete(BODY)


async def test_failed_requests_are_not_cached(repo, model):
    model.fail(500)
    with pytest.raises(ProviderError):
        await Completions(repo, GROQ, "user-1", "r").complete(BODY)
    assert repo.cache == {}
    assert repo.usage == []
