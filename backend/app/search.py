import html
import re
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from fastapi import Depends

from app.config import Settings, get_settings
from app.net import tls_context

BRAVE_URL = "https://api.search.brave.com/res/v1/web/search"
RESULTS_PER_SEARCH = 6


class SearchError(Exception):
    pass


Search = Callable[[str], Awaitable[list[dict[str, str]]]]


def _plain_text(value: Any, limit: int) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", str(value or ""))).strip()[:limit]


def brave_search(api_key: str) -> Search:
    async def search(query: str) -> list[dict[str, str]]:
        try:
            async with httpx.AsyncClient(timeout=15, verify=tls_context()) as client:
                response = await client.get(
                    BRAVE_URL,
                    params={"q": query[:400], "count": str(RESULTS_PER_SEARCH)},
                    headers={"X-Subscription-Token": api_key, "Accept": "application/json"},
                )
            response.raise_for_status()
            results = (response.json().get("web") or {}).get("results") or []
        except (httpx.HTTPError, ValueError, AttributeError) as exc:
            raise SearchError("Web search failed") from exc
        return [
            {
                "title": _plain_text(result.get("title"), 200) or result["url"],
                "url": result["url"],
                "snippet": _plain_text(result.get("description"), 1000),
            }
            for result in results[:RESULTS_PER_SEARCH]
            # URLs become links in the UI, so only web links may pass.
            if str(result.get("url", "")).startswith(("https://", "http://"))
        ]

    return search


def search_dep(settings: Settings = Depends(get_settings)) -> Search | None:
    return brave_search(settings.brave_api_key) if settings.brave_api_key else None
