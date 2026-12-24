from decimal import Decimal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from app.auth import AuthUser, get_current_user
from app.providers import ProviderId
from app.supabase_repo import SupabaseRepository, repo_dep
from app.threads import get_own_thread

router = APIRouter(tags=["usage"])


class ModelPrice(BaseModel):
    """US dollars per million tokens."""

    provider: ProviderId
    model: str = Field(min_length=1, max_length=200)
    input_price: Decimal = Field(ge=0, le=100_000, decimal_places=6)
    output_price: Decimal = Field(ge=0, le=100_000, decimal_places=6)
    cached_price: Decimal | None = Field(default=None, ge=0, le=100_000, decimal_places=6)


@router.get("/usage")
async def total_usage(
    user: AuthUser = Depends(get_current_user), repo: SupabaseRepository = Depends(repo_dep)
) -> dict:
    return await repo.usage_summary(user.id)


@router.get("/threads/{thread_id}/usage")
async def thread_usage(
    thread: dict = Depends(get_own_thread),
    user: AuthUser = Depends(get_current_user),
    repo: SupabaseRepository = Depends(repo_dep),
) -> dict:
    return await repo.usage_summary(user.id, thread["id"])


@router.get("/prices")
async def list_prices(
    user: AuthUser = Depends(get_current_user), repo: SupabaseRepository = Depends(repo_dep)
) -> list[dict]:
    return await repo.list_prices(user.id)


@router.put("/prices", status_code=status.HTTP_204_NO_CONTENT)
async def save_price(
    body: ModelPrice,
    user: AuthUser = Depends(get_current_user),
    repo: SupabaseRepository = Depends(repo_dep),
) -> None:
    """Applies to calls from now on. Recorded costs do not change."""
    await repo.save_price(user.id, {**body.model_dump(mode="json"), "model": body.model.strip()})


@router.delete("/prices", status_code=status.HTTP_204_NO_CONTENT)
async def delete_price(
    provider: ProviderId,
    model: str,
    user: AuthUser = Depends(get_current_user),
    repo: SupabaseRepository = Depends(repo_dep),
) -> None:
    await repo.delete_price(user.id, provider, model)
