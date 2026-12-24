from uuid import uuid4

import pytest

PRICE = {"provider": "openrouter", "model": "openai/gpt", "input_price": "1.5", "output_price": "3"}


@pytest.mark.parametrize("path", ["/usage", "/prices", "/api-keys", f"/threads/{uuid4()}/usage"])
def test_requires_login(client, path):
    assert client.get(path).status_code == 401


def test_usage_is_limited_to_the_user_and_thread(user_client, thread):
    assert user_client.get("/usage").json() == {"user_id": "user-1", "thread_id": None}
    url = f"/threads/{thread['id']}/usage"
    assert user_client.get(url).json() == {"user_id": "user-1", "thread_id": thread["id"]}
    assert user_client.get(f"/threads/{uuid4()}/usage").status_code == 404


def test_save_and_delete_price(user_client):
    assert user_client.put("/prices", json=PRICE).status_code == 204
    assert user_client.get("/prices").json() == [{**PRICE, "cached_price": None}]

    params = {"provider": "openrouter", "model": "openai/gpt"}
    assert user_client.delete("/prices", params=params).status_code == 204
    assert user_client.get("/prices").json() == []


@pytest.mark.parametrize("value", ["-1", "NaN", "Infinity", "100001", "abc", "0.0000001"])
def test_invalid_prices_are_rejected(user_client, value):
    assert user_client.put("/prices", json={**PRICE, "input_price": value}).status_code == 422
