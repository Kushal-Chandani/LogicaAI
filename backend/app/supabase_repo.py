from typing import Any

import httpx
from fastapi import Depends, HTTPException, status

from app.config import Settings, get_settings
from app.net import tls_context


class SupabaseRepository:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.headers = {
            "apikey": settings.supabase_service_role_key,
            "Authorization": f"Bearer {settings.supabase_service_role_key}",
            "Content-Type": "application/json",
        }

    async def _rpc(self, name: str, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15, verify=tls_context()) as client:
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
        async with httpx.AsyncClient(timeout=10, verify=tls_context()) as client:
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

    async def _rest(
        self,
        method: str,
        table: str,
        params: dict[str, str] | None = None,
        json: Any = None,
        prefer: str = "return=representation",
    ) -> list[dict[str, Any]]:
        """Call a table directly. The service role bypasses RLS: always filter by user_id."""
        async with httpx.AsyncClient(timeout=15, verify=tls_context()) as client:
            response = await client.request(
                method,
                f"{self.settings.supabase_url}/rest/v1/{table}",
                headers={**self.headers, "Prefer": prefer},
                params=params,
                json=json,
            )
        if response.status_code >= 400:
            raise HTTPException(status_code=response.status_code, detail=response.text)
        return response.json()

    async def spend_credit(self, user_id: str, run_id: str) -> dict[str, Any]:
        return await self._rpc("spend_credit", {"p_user_id": user_id, "p_run_id": run_id})

    async def refund_credit(self, user_id: str, run_id: str) -> dict[str, Any]:
        return await self._rpc("refund_credit", {"p_user_id": user_id, "p_run_id": run_id})

    async def add_usage(self, event: dict[str, Any]) -> None:
        await self._rest("POST", "usage_events", json=event)

    async def list_provider_keys(self, user_id: str) -> list[dict[str, Any]]:
        return await self._rest(
            "GET", "provider_keys", {"user_id": f"eq.{user_id}", "select": "provider,base_url,model,key_hint"}
        )

    async def get_provider_key(self, user_id: str, provider: str) -> dict[str, Any] | None:
        rows = await self._rest("GET", "provider_keys", {"user_id": f"eq.{user_id}", "provider": f"eq.{provider}"})
        return rows[0] if rows else None

    async def save_provider_key(self, user_id: str, provider: str, row: dict[str, Any]) -> None:
        await self._rest(
            "POST",
            "provider_keys",
            json={**row, "user_id": user_id, "provider": provider},
            prefer="return=representation,resolution=merge-duplicates",
        )

    async def delete_provider_key(self, user_id: str, provider: str) -> None:
        await self._rest("DELETE", "provider_keys", {"user_id": f"eq.{user_id}", "provider": f"eq.{provider}"})

    async def list_threads(self, user_id: str) -> list[dict[str, Any]]:
        return await self._rest(
            "GET", "threads", {"user_id": f"eq.{user_id}", "order": "updated_at.desc", "limit": "200"}
        )

    async def get_thread(self, user_id: str, thread_id: str) -> dict[str, Any] | None:
        rows = await self._rest("GET", "threads", {"user_id": f"eq.{user_id}", "id": f"eq.{thread_id}"})
        return rows[0] if rows else None

    async def create_thread(self, user_id: str, title: str, provider: str, model: str) -> dict[str, Any]:
        row = {"user_id": user_id, "title": title, "provider": provider, "model": model}
        return (await self._rest("POST", "threads", json=row))[0]

    async def update_thread(self, user_id: str, thread_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        params = {"user_id": f"eq.{user_id}", "id": f"eq.{thread_id}"}
        rows = await self._rest("PATCH", "threads", params, changes)
        if not rows:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thread not found")
        return rows[0]

    async def delete_thread(self, user_id: str, thread_id: str) -> None:
        await self._rest("DELETE", "threads", {"user_id": f"eq.{user_id}", "id": f"eq.{thread_id}"})

    async def list_messages(self, user_id: str, thread_id: str) -> list[dict[str, Any]]:
        """The newest messages of a thread, oldest first."""
        params = {
            "user_id": f"eq.{user_id}",
            "thread_id": f"eq.{thread_id}",
            "order": "seq.desc",
            "limit": "500",
        }
        return (await self._rest("GET", "messages", params))[::-1]

    async def add_messages(
        self, user_id: str, thread_id: str, messages: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        rows = [{**message, "user_id": user_id, "thread_id": thread_id} for message in messages]
        saved = await self._rest("POST", "messages", json=rows)
        # The trigger sets updated_at on any update, which moves the thread to the top.
        await self.update_thread(user_id, thread_id, {"user_id": user_id})
        return sorted(saved, key=lambda row: row["seq"])


def repo_dep(settings: Settings = Depends(get_settings)) -> SupabaseRepository:
    return SupabaseRepository(settings)
