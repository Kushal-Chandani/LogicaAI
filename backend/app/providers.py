from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.auth import AuthUser, get_current_user
from app.config import Settings, get_settings
from app.crypto import DecryptionError, decrypt, encrypt
from app.llm import ProviderConfig
from app.net import validate_public_url
from app.supabase_repo import SupabaseRepository, repo_dep

ProviderId = Literal["custom", "groq", "openrouter", "nvidia"]

# Base URLs of the built-in providers. Users supply the URL for "custom".
PROVIDERS: dict[str, tuple[str, str | None]] = {
    "groq": ("Groq", "https://api.groq.com/openai/v1"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1"),
    "nvidia": ("NVIDIA NIM", "https://integrate.api.nvidia.com/v1"),
    "custom": ("Custom endpoint", None),
}

router = APIRouter(prefix="/providers", tags=["providers"])


class SaveProviderRequest(BaseModel):
    model: str = Field(min_length=1, max_length=200)
    api_key: str | None = Field(default=None, min_length=1, max_length=1000)
    base_url: str | None = Field(default=None, max_length=500)


class Provider(BaseModel):
    id: str
    name: str
    base_url: str | None
    model: str | None = None
    key_hint: str | None = None
    configured: bool = False


def _context(user_id: str, provider: str) -> str:
    return f"provider_keys:{user_id}:{provider}"


@router.get("")
async def list_providers(
    user: AuthUser = Depends(get_current_user), repo: SupabaseRepository = Depends(repo_dep)
) -> list[Provider]:
    saved = {row["provider"]: row for row in await repo.list_provider_keys(user.id)}
    providers = []
    for provider_id, (name, base_url) in PROVIDERS.items():
        provider = Provider(id=provider_id, name=name, base_url=base_url)
        if row := saved.get(provider_id):
            provider.base_url = row["base_url"]
            provider.model = row["model"]
            provider.key_hint = row["key_hint"]
            provider.configured = True
        providers.append(provider)
    return providers


@router.put("/{provider}", status_code=status.HTTP_204_NO_CONTENT)
async def save_provider(
    provider: ProviderId,
    body: SaveProviderRequest,
    user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: SupabaseRepository = Depends(repo_dep),
) -> None:
    existing = await repo.get_provider_key(user.id, provider)
    base_url = PROVIDERS[provider][1]
    if base_url is None:
        base_url = body.base_url or (existing or {}).get("base_url") or ""
        try:
            base_url = validate_public_url(base_url)
        except ValueError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    api_key = body.api_key.strip() if body.api_key else None
    if not api_key and (existing is None or existing["base_url"] != base_url):
        # Never send a stored key to a different address than the one it was saved for.
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "API key is required")
    if api_key and not (api_key.isascii() and api_key.isprintable()):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "API key contains invalid characters")

    row = {"base_url": base_url, "model": body.model.strip()}
    if api_key:
        row["encrypted_key"] = encrypt(settings.logicaai_encryption_key, api_key, _context(user.id, provider))
        row["key_hint"] = api_key[-4:] if len(api_key) >= 12 else ""
    else:
        row["encrypted_key"] = existing["encrypted_key"]
        row["key_hint"] = existing["key_hint"]
    await repo.save_provider_key(user.id, provider, row)


@router.delete("/{provider}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_provider(
    provider: ProviderId,
    user: AuthUser = Depends(get_current_user),
    repo: SupabaseRepository = Depends(repo_dep),
) -> None:
    await repo.delete_provider_key(user.id, provider)


async def load_provider(
    repo: SupabaseRepository, settings: Settings, user_id: str, provider: str
) -> ProviderConfig:
    row = await repo.get_provider_key(user_id, provider)
    if row is None:
        name = PROVIDERS[provider][0]
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Add an API key for {name} first")
    try:
        api_key = decrypt(settings.logicaai_encryption_key, row["encrypted_key"], _context(user_id, provider))
    except DecryptionError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "The stored API key can no longer be read. Please enter it again"
        ) from exc
    return ProviderConfig(provider=provider, base_url=row["base_url"], api_key=api_key)
