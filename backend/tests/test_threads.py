from uuid import uuid4

from app import main, threads
from app.auth import AuthUser, get_current_user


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
    assert user_client.post(f"{url}/messages", json={"content": "x"}).status_code == 404
    assert repo.threads[thread["id"]]["title"] == "First question"


def test_long_history_keeps_the_newest_messages(monkeypatch):
    monkeypatch.setattr(threads, "MAX_HISTORY_CHARS", 10)
    messages = [
        {"role": role, "content": content}
        for role, content in [("user", "aaaa"), ("assistant", "bbbb"), ("user", "cccc")]
    ]

    # "bbbb" fits, but history must not start with an answer.
    assert threads.recent_history(messages) == [{"role": "user", "content": "cccc"}]


def test_old_citation_numbers_are_not_replayed():
    messages = [
        {"role": "user", "content": "Is [1] a citation?"},
        {"role": "assistant", "content": "Far [1, 2]. a[0]", "sources": [{"id": 1}]},
    ]

    assert [m["content"] for m in threads.recent_history(messages)] == ["Is [1] a citation?", "Far . a"]
