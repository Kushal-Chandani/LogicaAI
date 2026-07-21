import pytest
from fastapi import HTTPException

from app.auth import get_current_user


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
