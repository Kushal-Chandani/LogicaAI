import os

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
