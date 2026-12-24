from dataclasses import dataclass

import httpx
from fastapi import Depends, Header, HTTPException, status

from app.config import Settings, get_settings
from app.net import tls_context


@dataclass(frozen=True)
class AuthUser:
    id: str
    email: str | None = None


class SupabaseAuthClient:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def get_user(self, access_token: str) -> AuthUser:
        headers = {
            "apikey": self.settings.supabase_anon_key,
            "Authorization": f"Bearer {access_token}",
        }
        async with httpx.AsyncClient(timeout=10, verify=tls_context()) as client:
            response = await client.get(f"{self.settings.supabase_url}/auth/v1/user", headers=headers)

        if response.status_code != status.HTTP_200_OK:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Supabase session")

        payload = response.json()
        user_id = payload.get("id")
        if not user_id:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Supabase session")
        return AuthUser(id=user_id, email=payload.get("email"))


def get_auth_client(settings: Settings = Depends(get_settings)) -> SupabaseAuthClient:
    return SupabaseAuthClient(settings)


async def get_current_user(
    authorization: str | None = Header(default=None),
    auth_client: SupabaseAuthClient = Depends(get_auth_client),
) -> AuthUser:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")
    return await auth_client.get_user(token)
