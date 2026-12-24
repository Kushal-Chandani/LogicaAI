import json

import pytest

from app import main, openai_api
from app.auth import get_current_user

BODY = {"model": "groq/llama", "messages": [{"role": "user", "content": "Hi"}]}


@pytest.fixture
def key(user_client, groq):
    """An API key of USER, with the browser login removed."""
    created = user_client.post("/api-keys", json={"name": "Laptop"}).json()
    del main.app.dependency_overrides[get_current_user]
    return created["key"]


def call(client, key, body=BODY, **headers):
    return client.post("/v1/chat/completions", json=body, headers={"Authorization": f"Bearer {key}", **headers})


def test_key_is_shown_once_and_stored_as_a_hash(user_client, repo):
    created = user_client.post("/api-keys", json={"name": "Laptop"}).json()

    assert created["key"].startswith("lgai_")
    assert created["key"] not in str(repo.api_keys)
    listed = user_client.get("/api-keys")
    assert created["key"] not in listed.text
    assert "key_hash" not in listed.text
    assert listed.json()[0]["key_hint"] == created["key"][-4:]


def test_deleted_key_stops_working(user_client, repo):
    created = user_client.post("/api-keys", json={"name": "Laptop"}).json()
    assert user_client.delete(f"/api-keys/{created['id']}").status_code == 204
    assert call(user_client, created["key"]).status_code == 401


@pytest.mark.parametrize("key", ["", "lgai_wrong", "a-supabase-token"])
def test_invalid_key(client, key):
    response = call(client, key)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_api_key"


def test_forwards_the_request(client, key, model, repo):
    model.reply("Hello")

    response = call(client, key, {**BODY, "temperature": 0.2, "stream": False})

    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "Hello"
    assert response.json()["model"] == "groq/llama"
    assert response.headers["x-logicaai-cache"] == "miss"
    assert model.bodies() == [{"model": "llama", "messages": BODY["messages"], "temperature": 0.2}]
    assert repo.entitlement["credits"] == 4
    assert repo.usage[0]["thread_id"] is None


def test_cached_requests_are_free(client, key, model, repo):
    model.reply("Hello")
    model.reply("Fresh")

    call(client, key)
    repeated = call(client, key, {**BODY, "stream": True})
    assert repeated.headers["x-logicaai-cache"] == "hit"
    assert repo.entitlement["credits"] == 4

    fresh = call(client, key, **{"Cache-Control": "no-cache"})
    assert fresh.json()["choices"][0]["message"]["content"] == "Fresh"
    assert repo.entitlement["credits"] == 3


def test_streaming(client, key, model):
    tool_call = {"id": "c", "type": "function", "function": {"name": "f", "arguments": "{}"}}
    model.replies.append(
        {
            "choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [tool_call]}, "finish_reason": "tool_calls"}],
            "usage": {"prompt_tokens": 1},
        }
    )

    body = {**BODY, "stream": True, "stream_options": {"include_usage": True}}
    response = call(client, key, body)

    assert response.headers["content-type"].startswith("text/event-stream")
    lines = [line[6:] for line in response.text.splitlines() if line]
    assert lines.pop() == "[DONE]"
    first, finish, usage = map(json.loads, lines)
    assert first["object"] == "chat.completion.chunk"
    assert first["choices"][0]["delta"] == {"role": "assistant", "tool_calls": [{"index": 0, **tool_call}]}
    assert finish["choices"][0]["finish_reason"] == "tool_calls"
    assert usage["choices"] == []
    assert usage["usage"] == {"prompt_tokens": 1}


def test_no_credits(client, key, model, repo):
    repo.entitlement["credits"] = 0

    response = call(client, key)

    assert response.status_code == 402
    assert model.requests == []


def test_provider_failure_is_refunded(client, key, model, repo):
    model.fail(429, {"error": {"message": "slow down"}})

    response = call(client, key)

    assert response.status_code == 502
    assert "slow down" in response.json()["error"]["message"]
    assert repo.entitlement["credits"] == 5


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ([], 400),
        ({"model": "groq/llama"}, 400),
        ({"model": 1, "messages": [{}]}, 400),
        ({**BODY, "messages": []}, 400),
        ({**BODY, "model": "llama"}, 404),
        ({**BODY, "model": "groq/"}, 404),
        ({**BODY, "model": "nvidia/x"}, 400),
    ],
)
def test_invalid_requests_cost_nothing(client, key, repo, body, status):
    response = call(client, key, body)

    assert response.status_code == status
    assert response.json()["error"]["message"]
    assert repo.entitlement["credits"] == 5


def test_large_requests_are_rejected(client, key, monkeypatch):
    monkeypatch.setattr(openai_api, "MAX_BODY_BYTES", 10)
    assert call(client, key).status_code == 413
