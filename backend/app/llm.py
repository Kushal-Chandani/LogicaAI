"""Client for OpenAI-compatible chat completion APIs."""

import json
from dataclasses import dataclass, field
from typing import Any

import httpx

from app import net

TIMEOUT_SECONDS = 120
MAX_RESPONSE_BYTES = 5_000_000


class ProviderError(Exception):
    """The model provider could not be used. The message is safe to show to the user."""


@dataclass(frozen=True)
class ProviderConfig:
    provider: str
    base_url: str
    api_key: str = field(repr=False)


async def chat_completion(config: ProviderConfig, body: dict[str, Any]) -> dict[str, Any]:
    raw = bytearray()
    try:
        async with net.public_client(TIMEOUT_SECONDS) as client:
            async with client.stream(
                "POST",
                f"{config.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {config.api_key}"},
                json=body,
            ) as response:
                async for chunk in response.aiter_bytes():
                    raw += chunk
                    if len(raw) > MAX_RESPONSE_BYTES:
                        raise ProviderError("The model provider sent too much data")
                status_code = response.status_code
    except httpx.TimeoutException as exc:
        raise ProviderError("The model provider took too long to respond") from exc
    except httpx.HTTPError as exc:
        raise ProviderError("Could not connect to the model provider") from exc

    try:
        data = json.loads(raw)
    except ValueError:
        data = None

    if status_code != 200:
        raise ProviderError(f"The model provider returned an error ({status_code}){_error_detail(data)}")
    try:
        if not isinstance(data["choices"][0]["message"], dict):
            raise TypeError
    except (TypeError, KeyError, IndexError) as exc:
        raise ProviderError("The model provider sent an unexpected response") from exc
    return data


def _error_detail(data: Any) -> str:
    error = data.get("error") if isinstance(data, dict) else None
    message = error.get("message") if isinstance(error, dict) else error
    return f": {message[:300]}" if isinstance(message, str) else ""


def token_usage(completion: dict[str, Any]) -> dict[str, int]:
    """Token counts of a completion. Providers may leave out any of them."""
    usage = completion.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    details = usage.get("prompt_tokens_details")
    details = details if isinstance(details, dict) else {}

    def count(value: Any) -> int:
        return min(max(value, 0), 2**31 - 1) if isinstance(value, int) else 0

    input_tokens = count(usage.get("prompt_tokens"))
    return {
        "input_tokens": input_tokens,
        "output_tokens": count(usage.get("completion_tokens")),
        # Cached tokens are part of the input tokens.
        "cached_tokens": min(count(details.get("cached_tokens")), input_tokens),
    }
