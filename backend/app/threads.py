from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.agent import without_citations
from app.auth import AuthUser, get_current_user
from app.providers import ProviderId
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


async def get_own_thread(
    thread_id: UUID,
    user: AuthUser = Depends(get_current_user),
    repo: SupabaseRepository = Depends(repo_dep),
) -> dict[str, Any]:
    thread = await repo.get_thread(user.id, str(thread_id))
    if thread is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Thread not found")
    return thread


def recent_history(messages: list[dict[str, Any]]) -> list[dict[str, str]]:
    """The newest messages that fit in MAX_HISTORY_CHARS, starting with a user message."""
    history: list[dict[str, str]] = []
    size = 0
    for message in reversed(messages):
        content = without_citations(message)
        size += len(content)
        if size > MAX_HISTORY_CHARS:
            break
        history.append({"role": message["role"], "content": content})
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
