from uuid import uuid4

import httpx
import pytest

from app import main, threads
from app.auth import AuthUser, get_current_user


def ask(client, thread, content="Hello"):
    return client.post(f"/threads/{thread['id']}/messages", json={"content": content})


def test_requires_login(client):
    assert client.get("/threads").status_code == 401
    assert client.get(f"/threads/{uuid4()}").status_code == 401
    assert client.post(f"/threads/{uuid4()}/messages", json={"content": "x"}).status_code == 401


def test_create_list_rename_and_delete(user_client):
    body = {"title": "  A long\nquestion " + "x" * 200, "provider": "groq", "model": "llama"}
    created = user_client.post("/threads", json=body)
    thread = created.json()

    assert created.status_code == 201
    assert thread["title"].startswith("A long question x")
    assert len(thread["title"]) == 80
    assert [t["id"] for t in user_client.get("/threads").json()] == [thread["id"]]

    url = f"/threads/{thread['id']}"
    assert user_client.patch(url, json={"title": "New", "model": "other"}).json()["title"] == "New"
    assert user_client.get(url).json()["model"] == "other"
    assert user_client.delete(url).status_code == 204
    assert user_client.get(url).status_code == 404


def test_other_users_cannot_touch_a_thread(user_client, thread, repo):
    main.app.dependency_overrides[get_current_user] = lambda: AuthUser(id="user-2")
    url = f"/threads/{thread['id']}"

    assert user_client.get("/threads").json() == []
    assert user_client.get(url).status_code == 404
    assert user_client.patch(url, json={"title": "Mine"}).status_code == 404
    assert user_client.delete(url).status_code == 404
    assert ask(user_client, thread).status_code == 404
    assert repo.threads[thread["id"]]["title"] == "First question"


def test_answer_is_stored_and_context_is_replayed(user_client, thread, model):
    model.reply("Hi there")
    model.reply("You said hello")

    first = ask(user_client, thread, "Hello")
    ask(user_client, thread, "What did I say?")

    assert [m["content"] for m in first.json()] == ["Hello", "Hi there"]
    assert str(model.requests[0].url) == "https://api.groq.com/openai/v1/chat/completions"
    assert model.requests[0].headers["authorization"] == "Bearer gsk_secret_key_1234"
    assert model.bodies()[1] == {
        "model": "llama",
        "messages": [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi there"},
            {"role": "user", "content": "What did I say?"},
        ],
    }
    stored = user_client.get(f"/threads/{thread['id']}").json()["messages"]
    assert [m["role"] for m in stored] == ["user", "assistant"] * 2


def test_threads_do_not_share_context(user_client, thread, model):
    model.reply("one")
    model.reply("two")
    other = user_client.post("/threads", json={"title": "b", "provider": "groq", "model": "llama"}).json()

    ask(user_client, thread, "secret")
    ask(user_client, other, "hello")

    assert model.bodies()[1]["messages"] == [{"role": "user", "content": "hello"}]


def test_no_credits_means_no_model_call(user_client, thread, model, repo):
    repo.entitlement = {"credits": 0, "status": "active"}

    assert ask(user_client, thread).status_code == 402
    assert model.requests == []


def test_missing_provider_key(user_client, thread, model):
    user_client.delete("/providers/groq")

    response = ask(user_client, thread)

    assert response.status_code == 400
    assert response.json()["detail"] == "Add an API key for Groq first"


def test_unreadable_key_asks_for_it_again(user_client, thread, repo):
    row = repo.provider_keys["user-1", "groq"]
    repo.provider_keys["user-1", "groq"] = {**row, "encrypted_key": "A" * 64}

    assert ask(user_client, thread).status_code == 409


def queue_error(model):
    model.fail(401, {"error": {"message": "bad key"}})


def queue_redirect(model):
    model.replies.append(httpx.Response(307, headers={"location": "http://127.0.0.1/"}))


@pytest.mark.parametrize(
    ("queue", "detail"),
    [
        (queue_error, "returned an error (401): bad key"),
        (queue_redirect, "returned an error (307)"),
        (lambda m: m.replies.append(httpx.Response(200, text="<html>")), "unexpected response"),
        (lambda m: m.replies.append({"choices": []}), "unexpected response"),
        (lambda m: m.replies.append(httpx.ReadTimeout("slow")), "took too long"),
        (lambda m: m.replies.append(httpx.ConnectError("no")), "Could not connect"),
        (lambda m: m.replies.append(httpx.Response(200, content=b"x" * 5_000_001)), "too much data"),
        (lambda m: m.reply(""), "empty answer"),
    ],
)
def test_provider_failure_stores_nothing(user_client, thread, model, repo, queue, detail):
    queue(model)

    response = ask(user_client, thread)

    assert response.status_code == 502
    assert detail in response.json()["detail"]
    assert len(model.requests) == 1
    assert repo.messages == []


def test_message_length_is_limited(user_client, thread):
    assert ask(user_client, thread, "").status_code == 422
    assert ask(user_client, thread, "x" * 20_001).status_code == 422


def test_long_history_keeps_the_newest_messages(monkeypatch):
    monkeypatch.setattr(threads, "MAX_HISTORY_CHARS", 10)
    messages = [
        {"role": role, "content": content}
        for role, content in [("user", "aaaa"), ("assistant", "bbbb"), ("user", "cccc")]
    ]

    # "bbbb" fits, but history must not start with an answer.
    assert threads.recent_history(messages) == [{"role": "user", "content": "cccc"}]
