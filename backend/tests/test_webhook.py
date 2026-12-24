import hashlib
import hmac
import json
import time

import pytest

PATHS = ["/billing/webhook", "/api/webhooks/stripe"]


def event(event_type="checkout.session.completed", **session) -> bytes:
    session = {
        "id": "cs_1",
        "object": "checkout.session",
        "client_reference_id": "user-1",
        "customer": "cus_1",
        "amount_total": 500,
        "currency": "usd",
        "payment_status": "paid",
        "metadata": {"user_id": "user-1", "credits": "5"},
        **session,
    }
    return json.dumps(
        {"id": "evt_1", "object": "event", "type": event_type, "data": {"object": session}}
    ).encode()


def post(client, payload: bytes, path=PATHS[0], secret="whsec_test", timestamp=None):
    timestamp = timestamp or int(time.time())
    digest = hmac.new(secret.encode(), f"{timestamp}.".encode() + payload, hashlib.sha256).hexdigest()
    return client.post(path, content=payload, headers={"stripe-signature": f"t={timestamp},v1={digest}"})


@pytest.mark.parametrize("path", PATHS)
def test_completed_checkout_grants_credits(client, repo, path):
    response = post(client, event(), path)

    assert response.status_code == 200
    assert repo.payments == [
        {
            "user_id": "user-1",
            "stripe_session_id": "cs_1",
            "stripe_customer_id": "cus_1",
            "amount_total": 500,
            "currency": "usd",
            "credits": 5,
        }
    ]


def test_user_falls_back_to_metadata(client, repo):
    response = post(client, event(client_reference_id=None, metadata={"user_id": "user-2"}))

    assert response.status_code == 200
    assert repo.payments[0]["user_id"] == "user-2"
    assert repo.payments[0]["credits"] == 5  # default from settings


def test_unpaid_checkout_grants_nothing_until_payment_arrives(client, repo):
    assert post(client, event(payment_status="unpaid")).status_code == 200
    assert repo.payments == []

    post(client, event("checkout.session.async_payment_succeeded"))
    assert len(repo.payments) == 1


def test_missing_user_is_rejected(client, repo):
    response = post(client, event(client_reference_id=None, metadata={}))

    assert response.status_code == 400
    assert repo.payments == []


def test_other_events_are_ignored(client, repo):
    response = post(client, event("checkout.session.expired"))

    assert response.status_code == 200
    assert repo.payments == []


def test_missing_signature_is_rejected(client, repo):
    response = client.post(PATHS[0], content=event())

    assert response.status_code == 400
    assert response.json()["detail"] == "Missing Stripe signature"
    assert repo.payments == []


@pytest.mark.parametrize(
    "forgery",
    [{"secret": "whsec_wrong"}, {"timestamp": 1_000_000_000}],
    ids=["wrong secret", "replayed old timestamp"],
)
def test_invalid_signature_is_rejected(client, repo, forgery):
    response = post(client, event(), **forgery)

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid Stripe webhook"
    assert repo.payments == []
