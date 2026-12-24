import json
import os
from uuid import uuid4

# app.main builds the app at import time, so settings must exist first. Assigning
# (rather than setdefault) keeps a developer's real .env out of the tests.
TEST_ENV = {
    "FRONTEND_URL": "http://localhost:3000",
    "CORS_ORIGINS": "http://localhost:3000, http://127.0.0.1:3000",
    "SUPABASE_URL": "https://example.supabase.co",
    "SUPABASE_ANON_KEY": "anon-key",
    "SUPABASE_SERVICE_ROLE_KEY": "service-key",
    "STRIPE_SECRET_KEY": "sk_test_dummy",
    "STRIPE_WEBHOOK_SECRET": "whsec_test",
    "STRIPE_PRICE_ID": "price_test",
    "LOGICAAI_COUPON_CODE": "SID_DRDROID",
    "LOGICAAI_INITIAL_CREDITS": "5",
    "BRAVE_API_KEY": "",
    "LOGICAAI_ENCRYPTION_KEY": "MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTIzNDU2Nzg5MDE=",
}
os.environ.update(TEST_ENV)

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main
from app.auth import AuthUser, get_current_user
from app.config import Settings
from app.supabase_repo import repo_dep

USER = AuthUser(id="user-1", email="a@example.com")


class FakeRepo:
    def __init__(self):
        self.synced = []
        self.redeemed = []
        self.payments = []
        self.entitlement = {"user_id": USER.id, "credits": 5, "status": "active"}
        self.provider_keys = {}
        self.threads = {}
        self.messages = []
        self.usage = []
        self.refunds = []
        self.cache = {}
        self.prices = {}
        self.api_keys = {}
        self.reports = {}
        self.ledger = [{"id": "l1", "delta": 5, "reason": "coupon", "created_at": "2026-01-01T00:00:00+00:00"}]

    async def sync_profile(self, user_id, email):
        self.synced.append((user_id, email))
        return {"user_id": user_id}

    async def redeem_coupon(self, user_id, coupon_code):
        self.redeemed.append((user_id, coupon_code))
        return {"credits": 5, "status": "active"}

    async def grant_payment_credits(self, **kwargs):
        self.payments.append(kwargs)
        return {"credits": kwargs["credits"], "status": "active"}

    async def get_entitlement(self, user_id):
        return self.entitlement

    async def spend_credit(self, user_id, run_id):
        if self.entitlement["credits"] < 1:
            return {"spent": False, "credits": 0}
        self.entitlement["credits"] -= 1
        return {"spent": True, "credits": self.entitlement["credits"]}

    async def refund_credit(self, user_id, run_id):
        self.refunds.append(run_id)
        self.entitlement["credits"] += 1
        return {"credits": self.entitlement["credits"]}

    async def add_usage(self, event):
        self.usage.append(event)

    async def list_credit_history(self, user_id):
        return self.ledger

    async def create_report(self, user_id, thread_id, title, sections):
        row = {
            "id": str(uuid4()),
            "user_id": user_id,
            "thread_id": thread_id,
            "title": title,
            "sections": sections,
            "created_at": "2026-12-24T12:00:00+00:00",
        }
        self.reports[row["id"]] = row
        return self._report_metadata(row)

    @staticmethod
    def _report_metadata(row):
        return {name: row[name] for name in ("id", "thread_id", "title", "created_at")}

    async def list_reports(self, user_id):
        return [self._report_metadata(row) for row in self.reports.values() if row["user_id"] == user_id]

    async def get_report(self, user_id, report_id):
        row = self.reports.get(report_id)
        return row if row and row["user_id"] == user_id else None

    async def delete_report(self, user_id, report_id):
        if await self.get_report(user_id, report_id):
            del self.reports[report_id]

    async def usage_summary(self, user_id, thread_id=None):
        return {"user_id": user_id, "thread_id": thread_id}

    async def get_cached_response(self, user_id, request_hash, since):
        response, created_at = self.cache.get((user_id, request_hash), (None, since))
        return response if created_at >= since else None

    async def save_cached_response(self, user_id, request_hash, response, now, ttl):
        self.cache[user_id, request_hash] = (response, now)

    async def list_prices(self, user_id):
        return [price for (owner, *_), price in self.prices.items() if owner == user_id]

    async def get_price(self, user_id, provider, model):
        return self.prices.get((user_id, provider, model))

    async def save_price(self, user_id, price):
        self.prices[user_id, price["provider"], price["model"]] = price

    async def delete_price(self, user_id, provider, model):
        self.prices.pop((user_id, provider, model), None)

    async def list_api_keys(self, user_id):
        return [{k: v for k, v in r.items() if k != "key_hash"} for r in self.api_keys.values() if r["user_id"] == user_id]

    async def create_api_key(self, user_id, name, key_hash, key_hint):
        row = {"id": str(uuid4()), "user_id": user_id, "name": name, "key_hash": key_hash, "key_hint": key_hint}
        self.api_keys[row["id"]] = row
        return row

    async def delete_api_key(self, user_id, key_id):
        if self.api_keys.get(key_id, {}).get("user_id") == user_id:
            del self.api_keys[key_id]

    async def get_api_key_user(self, key_hash):
        return next((row["user_id"] for row in self.api_keys.values() if row["key_hash"] == key_hash), None)

    async def list_provider_keys(self, user_id):
        return [row for (owner, _), row in self.provider_keys.items() if owner == user_id]

    async def get_provider_key(self, user_id, provider):
        return self.provider_keys.get((user_id, provider))

    async def save_provider_key(self, user_id, provider, row):
        self.provider_keys[user_id, provider] = {**row, "provider": provider}

    async def delete_provider_key(self, user_id, provider):
        self.provider_keys.pop((user_id, provider), None)

    async def list_threads(self, user_id):
        return [thread for thread in self.threads.values() if thread["user_id"] == user_id]

    async def get_thread(self, user_id, thread_id):
        thread = self.threads.get(thread_id)
        return thread if thread and thread["user_id"] == user_id else None

    async def create_thread(self, user_id, title, provider, model):
        thread = {"id": str(uuid4()), "user_id": user_id, "title": title, "provider": provider, "model": model}
        self.threads[thread["id"]] = thread
        return thread

    async def update_thread(self, user_id, thread_id, changes):
        self.threads[thread_id].update(changes)
        return self.threads[thread_id]

    async def delete_thread(self, user_id, thread_id):
        del self.threads[thread_id]

    async def list_messages(self, user_id, thread_id):
        return [m for m in self.messages if m["user_id"] == user_id and m["thread_id"] == thread_id]

    async def add_messages(self, user_id, thread_id, messages):
        rows = [{**message, "user_id": user_id, "thread_id": thread_id} for message in messages]
        self.messages += rows
        return rows


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None)


@pytest.fixture
def repo() -> FakeRepo:
    return FakeRepo()


@pytest.fixture
def client(repo):
    """Client with a fake repository and no logged-in user."""
    main.app.dependency_overrides[repo_dep] = lambda: repo
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


@pytest.fixture
def user_client(client):
    """Same as client, with USER logged in."""
    main.app.dependency_overrides[get_current_user] = lambda: USER
    return client


@pytest.fixture
def mock_http(monkeypatch):
    """Answer every httpx.AsyncClient request with the given response; returns captured requests."""
    real_client = httpx.AsyncClient

    def install(status_code: int, json=None) -> list[httpx.Request]:
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(status_code, json=json)

        monkeypatch.setattr(
            httpx,
            "AsyncClient",
            lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
        )
        return requests

    return install


class FakeModel:
    """Stands in for the provider API: replays queued replies and records the requests."""

    def __init__(self):
        self.replies = []
        self.requests = []

    def reply(self, content=None, **message):
        self.replies.append({"choices": [{"message": {"role": "assistant", "content": content, **message}}]})

    def search(self, *queries):
        calls = [
            {"id": f"c{i}", "type": "function", "function": {"name": "web_search", "arguments": json.dumps({"query": q})}}
            for i, q in enumerate(queries)
        ]
        self.reply(tool_calls=calls)

    def fail(self, status_code, body=None):
        self.replies.append(httpx.Response(status_code, json=body or {}))

    def handle(self, request):
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, httpx.Response) else httpx.Response(200, json=reply)

    def bodies(self):
        return [json.loads(request.content) for request in self.requests]


@pytest.fixture
def model(monkeypatch):
    fake = FakeModel()
    monkeypatch.setattr(
        "app.net.public_client", lambda timeout: httpx.AsyncClient(transport=httpx.MockTransport(fake.handle))
    )
    return fake


@pytest.fixture
def groq(user_client):
    """USER has a Groq key."""
    response = user_client.put("/providers/groq", json={"model": "llama", "api_key": "gsk_secret_key_1234"})
    assert response.status_code == 204


@pytest.fixture
def thread(user_client, groq):
    body = {"title": "First question", "provider": "groq", "model": "llama"}
    return user_client.post("/threads", json=body).json()
