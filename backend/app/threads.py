from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.auth import AuthUser, get_current_user
from app.config import Settings, get_settings
from app.llm import ProviderError, chat_completion
from app.providers import ProviderId, load_provider
from app.supabase_repo import SupabaseRepository, repo_dep

# Older messages beyond this many characters are not replayed to the model.
MAX_HISTORY_CHARS = 200_000

router = APIRouter(prefix="/threads", tags=["threads"])


class CreateThreadRequest(BaseModel):
    title: str = Field(min_length=1, max_length=20_000)
    provider: ProviderId
    model: str = Field(min_length=1, max_length=200)


class UpdateThreadRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    provider: ProviderId | None = None
    model: str | None = Field(default=None, min_length=1, max_length=200)


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=20_000)


async def get_own_thread(
    thread_id: UUID,
    user: AuthUser = Depends(get_current_user),
    repo: SupabaseRepository = Depends(repo_dep),
) -> dict[str, Any]:
    thread = await repo.get_thread(user.id, str(thread_id))
    if thread is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Thread not found")
    return thread


async def require_credits(
    user: AuthUser = Depends(get_current_user), repo: SupabaseRepository = Depends(repo_dep)
) -> None:
    entitlement = await repo.get_entitlement(user.id)
    if entitlement["status"] != "active" or entitlement["credits"] < 1:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "You have no credits left")


def recent_history(messages: list[dict[str, Any]]) -> list[dict[str, str]]:
    """The newest messages that fit in MAX_HISTORY_CHARS, starting with a user message."""
    history: list[dict[str, str]] = []
    size = 0
    for message in reversed(messages):
        size += len(message["content"])
        if size > MAX_HISTORY_CHARS:
            break
        history.append({"role": message["role"], "content": message["content"]})
    history.reverse()
    while history and history[0]["role"] != "user":
        history.pop(0)
    return history


@router.get("")
async def list_threads(
    user: AuthUser = Depends(get_current_user), repo: SupabaseRepository = Depends(repo_dep)
) -> list[dict]:
    return await repo.list_threads(user.id)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_thread(
    body: CreateThreadRequest,
    user: AuthUser = Depends(get_current_user),
    repo: SupabaseRepository = Depends(repo_dep),
) -> dict:
    title = " ".join(body.title.split())[:80] or "New chat"
    return await repo.create_thread(user.id, title, body.provider, body.model.strip())


@router.get("/{thread_id}")
async def get_thread(
    thread: dict = Depends(get_own_thread),
    user: AuthUser = Depends(get_current_user),
    repo: SupabaseRepository = Depends(repo_dep),
) -> dict:
    return {**thread, "messages": await repo.list_messages(user.id, thread["id"])}


@router.patch("/{thread_id}")
async def update_thread(
    body: UpdateThreadRequest,
    thread: dict = Depends(get_own_thread),
    user: AuthUser = Depends(get_current_user),
    repo: SupabaseRepository = Depends(repo_dep),
) -> dict:
    changes = body.model_dump(exclude_none=True)
    return await repo.update_thread(user.id, thread["id"], changes) if changes else thread


@router.delete("/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_thread(
    thread: dict = Depends(get_own_thread),
    user: AuthUser = Depends(get_current_user),
    repo: SupabaseRepository = Depends(repo_dep),
) -> None:
    await repo.delete_thread(user.id, thread["id"])


@router.post("/{thread_id}/messages", dependencies=[Depends(require_credits)])
async def send_message(
    body: SendMessageRequest,
    thread: dict = Depends(get_own_thread),
    user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: SupabaseRepository = Depends(repo_dep),
) -> list[dict]:
    """Answer with the thread's model. Both messages are stored together, only on success."""
    config = await load_provider(repo, settings, user.id, thread["provider"])
    question = {"role": "user", "content": body.content}
    history = recent_history([*await repo.list_messages(user.id, thread["id"]), question])
    try:
        completion = await chat_completion(config, {"model": thread["model"], "messages": history})
    except ProviderError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc

    answer = completion["choices"][0]["message"].get("content")
    if not isinstance(answer, str) or not answer.strip():
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "The model returned an empty answer")
    return await repo.add_messages(user.id, thread["id"], [question, {"role": "assistant", "content": answer}])
