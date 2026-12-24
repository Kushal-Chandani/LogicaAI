import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException

from app.supabase_repo import SupabaseRepository

RPC = "https://example.supabase.co/rest/v1/rpc"


def assert_service_role(request):
    assert request.headers["apikey"] == "service-key"
    assert request.headers["authorization"] == "Bearer service-key"


async def test_sync_profile_calls_rpc(settings, mock_http):
    requests = mock_http(200, {"user_id": "user-1"})

    assert await SupabaseRepository(settings).sync_profile("user-1", None) == {"user_id": "user-1"}

    assert str(requests[0].url) == f"{RPC}/sync_profile"
    assert json.loads(requests[0].content) == {"p_user_id": "user-1", "p_email": None}
    assert_service_role(requests[0])


async def test_redeem_coupon_calls_rpc(settings, mock_http):
    requests = mock_http(200, {"credits": 5, "status": "active"})

    await SupabaseRepository(settings).redeem_coupon("user-1", "SID_DRDROID")

    assert str(requests[0].url) == f"{RPC}/redeem_coupon"
    assert json.loads(requests[0].content) == {"p_user_id": "user-1", "p_code": "SID_DRDROID"}


async def test_grant_payment_credits_calls_rpc(settings, mock_http):
    requests = mock_http(200, {"credits": 5, "status": "active"})

    await SupabaseRepository(settings).grant_payment_credits(
        user_id="user-1",
        stripe_session_id="cs_1",
        stripe_customer_id=None,
        amount_total=500,
        currency="usd",
        credits=5,
    )

    assert str(requests[0].url) == f"{RPC}/grant_payment_credits"
    assert json.loads(requests[0].content) == {
        "p_user_id": "user-1",
        "p_stripe_session_id": "cs_1",
        "p_stripe_customer_id": None,
        "p_amount_total": 500,
        "p_currency": "usd",
        "p_credits": 5,
    }


async def test_rpc_error_is_propagated(settings, mock_http):
    mock_http(400, {"message": "coupon_already_redeemed"})

    with pytest.raises(HTTPException) as exc:
        await SupabaseRepository(settings).redeem_coupon("user-1", "SID_DRDROID")

    assert exc.value.status_code == 400
    assert "coupon_already_redeemed" in exc.value.detail


async def test_get_entitlement_filters_by_user(settings, mock_http):
    row = {"user_id": "user-1", "credits": 5, "status": "active", "updated_at": "2026-01-01"}
    requests = mock_http(200, row)

    assert await SupabaseRepository(settings).get_entitlement("user-1") == row

    assert requests[0].url.path == "/rest/v1/entitlements"
    # The service role bypasses RLS, so this filter is what isolates users.
    assert requests[0].url.params["user_id"] == "eq.user-1"
    assert_service_role(requests[0])


async def test_missing_entitlement_is_inactive(settings, mock_http):
    mock_http(406, {})

    entitlement = await SupabaseRepository(settings).get_entitlement("user-1")

    assert entitlement == {"user_id": "user-1", "credits": 0, "status": "inactive"}


async def test_get_entitlement_error_is_propagated(settings, mock_http):
    mock_http(503, {})

    with pytest.raises(HTTPException) as exc:
        await SupabaseRepository(settings).get_entitlement("user-1")

    assert exc.value.status_code == 503


ROW = {"id": "t1", "user_id": "user-1", "seq": 1}


@pytest.mark.parametrize(
    "call",
    [
        lambda r: r.list_provider_keys("user-1"),
        lambda r: r.get_provider_key("user-1", "groq"),
        lambda r: r.delete_provider_key("user-1", "groq"),
        lambda r: r.list_threads("user-1"),
        lambda r: r.get_thread("user-1", "t1"),
        lambda r: r.update_thread("user-1", "t1", {"title": "x"}),
        lambda r: r.delete_thread("user-1", "t1"),
        lambda r: r.list_messages("user-1", "t1"),
    ],
)
async def test_every_table_query_filters_by_user(settings, mock_http, call):
    requests = mock_http(200, [ROW])

    await call(SupabaseRepository(settings))

    assert requests[0].url.params["user_id"] == "eq.user-1"


async def test_provider_key_list_leaves_out_the_ciphertext(settings, mock_http):
    requests = mock_http(200, [])

    await SupabaseRepository(settings).list_provider_keys("user-1")

    assert "encrypted_key" not in requests[0].url.params["select"]


async def test_missing_thread(settings, mock_http):
    mock_http(200, [])
    repository = SupabaseRepository(settings)

    assert await repository.get_thread("user-1", "t1") is None
    with pytest.raises(HTTPException) as exc:
        await repository.update_thread("user-1", "t1", {"title": "x"})
    assert exc.value.status_code == 404


async def test_messages_are_saved_in_one_request(settings, mock_http):
    requests = mock_http(200, [ROW])
    messages = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]

    await SupabaseRepository(settings).add_messages("user-1", "t1", messages)

    assert json.loads(requests[0].content) == [
        {"role": "user", "content": "a", "user_id": "user-1", "thread_id": "t1"},
        {"role": "assistant", "content": "b", "user_id": "user-1", "thread_id": "t1"},
    ]


@pytest.mark.parametrize(
    "call",
    [
        lambda r: r.get_cached_response("user-1", "h", datetime.now(UTC)),
        lambda r: r.save_cached_response("user-1", "h", {}, datetime.now(UTC), timedelta(hours=1)),
        lambda r: r.list_prices("user-1"),
        lambda r: r.list_credit_history("user-1"),
        lambda r: r.list_reports("user-1"),
        lambda r: r.get_report("user-1", "r1"),
        lambda r: r.delete_report("user-1", "r1"),
        lambda r: r.get_price("user-1", "groq", "m"),
        lambda r: r.delete_price("user-1", "groq", "m"),
        lambda r: r.list_api_keys("user-1"),
        lambda r: r.delete_api_key("user-1", "k1"),
    ],
)
async def test_every_other_query_filters_by_user(settings, mock_http, call):
    requests = mock_http(200, [{"response": {}}])

    await call(SupabaseRepository(settings))

    assert requests[0].url.params["user_id"] == "eq.user-1"
    assert "key_hash" not in requests[0].url.params.get("select", "")
