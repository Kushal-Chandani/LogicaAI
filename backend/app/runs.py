"""Runs the agent for a thread and streams its progress as server-sent events."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.agent import AgentRun
from app.auth import AuthUser, get_current_user
from app.config import Settings, get_settings
from app.llm import ProviderConfig, ProviderError, chat_completion, token_usage
from app.providers import load_provider
from app.search import Search, search_dep
from app.supabase_repo import SupabaseRepository, repo_dep
from app.threads import get_own_thread, recent_history

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/threads", tags=["runs"])

PING_SECONDS = 15

# Per process: threads being answered, and strong references to their tasks.
_active_threads: set[str] = set()
_tasks: set[asyncio.Task] = set()


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=20_000)


@router.post("/{thread_id}/messages")
async def send_message(
    body: SendMessageRequest,
    thread: dict = Depends(get_own_thread),
    user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: SupabaseRepository = Depends(repo_dep),
    search: Search | None = Depends(search_dep),
) -> StreamingResponse:
    """Spend one credit and research an answer.

    The run is a separate task, so it finishes and is saved even if the client disconnects."""
    if thread["id"] in _active_threads:
        raise HTTPException(status.HTTP_409_CONFLICT, "This chat is still working on the last question")
    _active_threads.add(thread["id"])
    try:
        config = await load_provider(repo, settings, user.id, thread["provider"])
        run_id = str(uuid4())
        charge = await repo.spend_credit(user.id, run_id)
        if not charge["spent"]:
            raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "You have no credits left")
    except BaseException:
        _active_threads.discard(thread["id"])
        raise

    events: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
    task = asyncio.create_task(
        _run(events, repo, config, search, user.id, thread, run_id, body.content, charge["credits"])
    )
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return StreamingResponse(
        _stream(events),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _stream(events: asyncio.Queue) -> AsyncIterator[str]:
    while True:
        try:
            event = await asyncio.wait_for(events.get(), PING_SECONDS)
        except TimeoutError:
            yield ": ping\n\n"  # keeps proxies from closing a quiet connection
            continue
        if event is None:
            return
        yield f"data: {json.dumps(event)}\n\n"


async def _run(
    events: asyncio.Queue,
    repo: SupabaseRepository,
    config: ProviderConfig,
    search: Search | None,
    user_id: str,
    thread: dict[str, Any],
    run_id: str,
    content: str,
    credits: int,
) -> None:
    async def complete(body: dict[str, Any]) -> dict[str, Any]:
        completion = await chat_completion(config, body)
        try:
            await repo.add_usage(
                {
                    "user_id": user_id,
                    "thread_id": thread["id"],
                    "run_id": run_id,
                    "provider": config.provider,
                    "model": thread["model"],
                    **token_usage(completion),
                }
            )
        except Exception:
            logger.exception("Could not record usage for run %s", run_id)
        return completion

    async def fail(message: str, refund: bool) -> None:
        remaining = credits
        if refund:
            try:
                remaining = (await repo.refund_credit(user_id, run_id))["credits"]
            except Exception:
                logger.exception("Could not refund run %s", run_id)
        events.put_nowait({"type": "error", "message": message, "credits": remaining})

    run = AgentRun(complete=complete, search=search, emit=events.put_nowait, model=thread["model"])
    question = {"role": "user", "content": content}
    try:
        history = recent_history([*await repo.list_messages(user_id, thread["id"]), question])
        answer, sources = await run.answer(history)
        saved = await repo.add_messages(
            user_id,
            thread["id"],
            [{**question, "sources": []}, {"role": "assistant", "content": answer, "sources": sources}],
        )
        events.put_nowait({"type": "done", "messages": saved, "credits": credits})
    except ProviderError as exc:
        # Searches cost us money. Refunding them would let a user-run endpoint search for free.
        await fail(str(exc), refund=run.searches == 0)
    except Exception:
        logger.exception("Run %s failed", run_id)
        await fail("Something went wrong. Your credit was returned.", refund=True)
    finally:
        _active_threads.discard(thread["id"])
        events.put_nowait(None)
