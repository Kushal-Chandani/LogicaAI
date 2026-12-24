"""LogicaAI API keys, used for the OpenAI-compatible endpoint."""

import hashlib
import secrets
from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from app.auth import AuthUser, get_current_user
from app.supabase_repo import SupabaseRepository, repo_dep

KEY_PREFIX = "lgai_"

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


class CreateKeyRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)


def hash_key(key: str) -> str:
    # The key is 256 random bits, so a fast unsalted hash is safe.
    return hashlib.sha256(key.encode()).hexdigest()


@router.get("")
async def list_keys(
    user: AuthUser = Depends(get_current_user), repo: SupabaseRepository = Depends(repo_dep)
) -> list[dict]:
    return await repo.list_api_keys(user.id)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_key(
    body: CreateKeyRequest,
    user: AuthUser = Depends(get_current_user),
    repo: SupabaseRepository = Depends(repo_dep),
) -> dict:
    """The key itself is only returned here. We store its hash."""
    key = KEY_PREFIX + secrets.token_urlsafe(32)
    row = await repo.create_api_key(user.id, body.name.strip() or "API key", hash_key(key), key[-4:])
    return {"id": row["id"], "name": row["name"], "key_hint": row["key_hint"], "key": key}


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_key(
    key_id: UUID,
    user: AuthUser = Depends(get_current_user),
    repo: SupabaseRepository = Depends(repo_dep),
) -> None:
    await repo.delete_api_key(user.id, str(key_id))
