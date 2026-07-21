import pytest
from fastapi import HTTPException

from app.auth import AuthUser
from app.billing import RedeemCouponRequest, redeem_coupon
from app.config import Settings


class FakeRepo:
    def __init__(self):
        self.synced = []
        self.redeemed = []

    async def sync_profile(self, user_id, email):
        self.synced.append((user_id, email))
        return {"user_id": user_id}

    async def redeem_coupon(self, user_id, coupon_code):
        self.redeemed.append((user_id, coupon_code))
        return {"credits": 5, "status": "active"}


def settings() -> Settings:
    return Settings(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="anon",
        supabase_service_role_key="service",
        stripe_secret_key="sk_test",
        stripe_webhook_secret="whsec",
        stripe_price_id="price_test",
    )


@pytest.mark.asyncio
async def test_redeem_coupon_accepts_sid_drdroid():
    repo = FakeRepo()
    response = await redeem_coupon(
        RedeemCouponRequest(code="sid_drdroid"),
        AuthUser(id="user-1", email="a@example.com"),
        settings(),
        repo,
    )

    assert response == {"credits": 5, "status": "active"}
    assert repo.synced == [("user-1", "a@example.com")]
    assert repo.redeemed == [("user-1", "SID_DRDROID")]


@pytest.mark.asyncio
async def test_redeem_coupon_rejects_wrong_code():
    repo = FakeRepo()

    with pytest.raises(HTTPException) as exc:
        await redeem_coupon(
            RedeemCouponRequest(code="WRONG"),
            AuthUser(id="user-1", email="a@example.com"),
            settings(),
            repo,
        )

    assert exc.value.status_code == 400
    assert repo.synced == []
    assert repo.redeemed == []
