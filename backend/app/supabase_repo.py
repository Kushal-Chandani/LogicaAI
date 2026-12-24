from typing import Any

import httpx
from fastapi import Depends, HTTPException, status

from app.config import Settings, get_settings


class SupabaseRepository:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.headers = {
            "apikey": settings.supabase_service_role_key,
            "Authorization": f"Bearer {settings.supabase_service_role_key}",
            "Content-Type": "application/json",
        }

    async def _rpc(self, name: str, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{self.settings.supabase_url}/rest/v1/rpc/{name}",
                headers=self.headers,
                json=payload,
            )
        if response.status_code >= 400:
            raise HTTPException(status_code=response.status_code, detail=response.text)
        data = response.json()
        return data if isinstance(data, dict) else {"data": data}

    async def sync_profile(self, user_id: str, email: str | None) -> dict[str, Any]:
        return await self._rpc("sync_profile", {"p_user_id": user_id, "p_email": email})

    async def redeem_coupon(self, user_id: str, coupon_code: str) -> dict[str, Any]:
        return await self._rpc("redeem_coupon", {"p_user_id": user_id, "p_code": coupon_code})

    async def grant_payment_credits(
        self,
        *,
        user_id: str,
        stripe_session_id: str,
        stripe_customer_id: str | None,
        amount_total: int | None,
        currency: str | None,
        credits: int,
    ) -> dict[str, Any]:
        return await self._rpc(
            "grant_payment_credits",
            {
                "p_user_id": user_id,
                "p_stripe_session_id": stripe_session_id,
                "p_stripe_customer_id": stripe_customer_id,
                "p_amount_total": amount_total,
                "p_currency": currency,
                "p_credits": credits,
            },
        )

    async def get_entitlement(self, user_id: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.settings.supabase_url}/rest/v1/entitlements",
                headers={**self.headers, "Accept": "application/vnd.pgrst.object+json"},
                params={"user_id": f"eq.{user_id}", "select": "user_id,credits,status,updated_at"},
            )
        if response.status_code == status.HTTP_406_NOT_ACCEPTABLE:
            return {"user_id": user_id, "credits": 0, "status": "inactive"}
        if response.status_code >= 400:
            raise HTTPException(status_code=response.status_code, detail=response.text)
        return response.json()


def repo_dep(settings: Settings = Depends(get_settings)) -> SupabaseRepository:
    return SupabaseRepository(settings)
