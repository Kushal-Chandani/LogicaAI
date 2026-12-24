import pytest
from fastapi import HTTPException

from app.auth import AuthUser, SupabaseAuthClient, get_current_user


class FakeAuthClient:
    async def get_user(self, token: str):
        return {"token": token}


@pytest.mark.asyncio
async def test_get_current_user_requires_bearer_token():
    with pytest.raises(HTTPException) as exc:
        await get_current_user(None, FakeAuthClient())

    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_get_current_user_passes_token_to_auth_client():
    user = await get_current_user("Bearer abc123", FakeAuthClient())

    assert user == {"token": "abc123"}


@pytest.mark.parametrize("header", ["Basic abc123", "Bearer ", "abc123"])
async def test_get_current_user_rejects_malformed_header(header):
    with pytest.raises(HTTPException) as exc:
        await get_current_user(header, FakeAuthClient())

    assert exc.value.status_code == 401


async def test_auth_client_returns_supabase_user(settings, mock_http):
    requests = mock_http(200, {"id": "user-1", "email": "a@example.com"})

    user = await SupabaseAuthClient(settings).get_user("token")

    assert user == AuthUser(id="user-1", email="a@example.com")
    assert str(requests[0].url) == "https://example.supabase.co/auth/v1/user"
    assert requests[0].headers["authorization"] == "Bearer token"
    assert requests[0].headers["apikey"] == "anon-key"


@pytest.mark.parametrize(("status", "body"), [(401, {}), (500, {}), (200, {"email": "a@example.com"})])
async def test_auth_client_rejects_invalid_session(settings, mock_http, status, body):
    mock_http(status, body)

    with pytest.raises(HTTPException) as exc:
        await SupabaseAuthClient(settings).get_user("token")

    assert exc.value.status_code == 401
