"""OpenAI-compatible endpoint: forwards to the user's own provider, with caching and usage tracking."""

import json
import time
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.api_keys import KEY_PREFIX, hash_key
from app.completions import Completions
from app.config import Settings, get_settings
from app.llm import ProviderError
from app.providers import PROVIDERS, load_provider
from app.supabase_repo import SupabaseRepository, repo_dep

MAX_BODY_BYTES = 2_000_000

router = APIRouter(prefix="/v1", tags=["openai"])


def error(status_code: int, message: str, code: str) -> JSONResponse:
    kind = "invalid_request_error" if status_code < 500 else "api_error"
    return JSONResponse({"error": {"message": message, "type": kind, "param": None, "code": code}}, status_code)


@router.post("/chat/completions", response_model=None)
async def chat_completions(
    request: Request,
    settings: Settings = Depends(get_settings),
    repo: SupabaseRepository = Depends(repo_dep),
) -> JSONResponse | StreamingResponse:
    """The model is written as "provider/model", for example "groq/llama-3.3-70b-versatile".

    Costs one credit, except for cached and failed requests. "Cache-Control: no-cache" skips the cache."""
    key = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    user_id = await repo.get_api_key_user(hash_key(key)) if key.startswith(KEY_PREFIX) else None
    if user_id is None:
        return error(401, "Invalid API key", "invalid_api_key")

    raw = bytearray()
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_BODY_BYTES:
            return error(413, "The request is too large", "request_too_large")
    try:
        body = json.loads(raw)
        provider, _, model = body["model"].partition("/")
        valid = isinstance(body["messages"], list) and bool(body["messages"])
    except (ValueError, TypeError, KeyError, AttributeError):
        valid = False
    if not valid:
        return error(400, "The body must be JSON with a model and messages", "invalid_request")
    if provider not in PROVIDERS or not model:
        names = ", ".join(PROVIDERS)
        return error(404, f'Write the model as "provider/model". Providers: {names}', "model_not_found")

    requested_model = body["model"]
    stream = body.pop("stream", False) is True
    options = body.pop("stream_options", None)
    include_usage = isinstance(options, dict) and options.get("include_usage") is True
    body["model"] = model

    try:
        config = await load_provider(repo, settings, user_id, provider)
    except HTTPException as exc:
        return error(exc.status_code, exc.detail, "provider_not_configured")

    run_id = str(uuid4())
    completions = Completions(repo, config, user_id, run_id)
    skip_cache = "no-cache" in request.headers.get("cache-control", "").lower()
    completion = None if skip_cache else await completions.cached(body)
    cache_status = "hit" if completion else "miss"
    if completion is None:
        if not (await repo.spend_credit(user_id, run_id))["spent"]:
            return error(402, "You have no credits left", "insufficient_credits")
        try:
            completion = await completions.fresh(body)
        except ProviderError as exc:
            await repo.refund_credit(user_id, run_id)
            return error(502, str(exc), "provider_error")
        except BaseException:
            await repo.refund_credit(user_id, run_id)
            raise

    completion = {**completion, "model": requested_model}
    headers = {"X-LogicaAI-Cache": cache_status}
    if stream:
        return StreamingResponse(
            _chunks(completion, include_usage), media_type="text/event-stream", headers=headers
        )
    return JSONResponse(completion, headers=headers)


def _chunks(completion: dict[str, Any], include_usage: bool) -> Iterator[str]:
    """Present a finished completion as a stream, for clients that always ask for one."""
    base = {
        "id": completion.get("id") or f"chatcmpl-{uuid4().hex}",
        "object": "chat.completion.chunk",
        "created": completion.get("created") or int(time.time()),
        "model": completion["model"],
    }

    def event(choices: list[dict[str, Any]], **extra: Any) -> str:
        return f"data: {json.dumps({**base, 'choices': choices, **extra})}\n\n"

    for position, choice in enumerate(completion["choices"]):
        index = choice.get("index", position)
        delta = {name: value for name, value in choice["message"].items() if value is not None}
        if calls := delta.get("tool_calls"):
            delta["tool_calls"] = [{"index": i, **call} for i, call in enumerate(calls)]
        yield event([{"index": index, "delta": delta, "finish_reason": None}])
        finish_reason = choice.get("finish_reason") or "stop"
        yield event([{"index": index, "delta": {}, "finish_reason": finish_reason}])
    if include_usage:
        yield event([], usage=completion.get("usage"))
    yield "data: [DONE]\n\n"
