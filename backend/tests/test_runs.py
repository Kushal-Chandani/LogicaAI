import asyncio
import json

import httpx
import pytest

from app import agent, completions, main, runs
from app.search import SearchError, search_dep

MOON = {"title": "Moon", "url": "https://moon.example", "snippet": "384,400 km"}
SUN = {"title": "Sun", "url": "https://sun.example", "snippet": "150 million km"}


@pytest.fixture
def web(user_client):
    """Enables web search; tests change what each query returns."""
    results = {"moon": [MOON], "sun": [SUN, MOON]}

    async def search(query):
        found = results.get(query, [])
        if isinstance(found, Exception):
            raise found
        return found

    main.app.dependency_overrides[search_dep] = lambda: search
    return results


def ask(client, thread, content="Hello"):
    return client.post(f"/threads/{thread['id']}/messages", json={"content": content})


def events(response):
    assert response.status_code == 200, response.text
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_answer_is_stored_and_context_is_replayed(user_client, thread, model):
    model.reply("Hi there")
    model.reply("You said hello")

    first = events(ask(user_client, thread, "Hello"))
    ask(user_client, thread, "What did I say?")

    assert [e["type"] for e in first] == ["thinking", "done"]
    assert [m["content"] for m in first[-1]["messages"]] == ["Hello", "Hi there"]
    assert str(model.requests[0].url) == "https://api.groq.com/openai/v1/chat/completions"
    assert model.requests[0].headers["authorization"] == "Bearer gsk_secret_key_1234"
    body = model.bodies()[1]
    assert body["model"] == "llama"
    assert "tools" not in body  # no search key configured
    assert "cannot search the web" in body["messages"][0]["content"]
    assert body["messages"][1:] == [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi there"},
        {"role": "user", "content": "What did I say?"},
    ]


def test_threads_do_not_share_context(user_client, thread, model):
    model.reply("one")
    model.reply("two")
    other = user_client.post("/threads", json={"title": "b", "provider": "groq", "model": "llama"}).json()

    ask(user_client, thread, "secret")
    ask(user_client, other, "hello")

    assert "secret" not in str(model.bodies()[1])


def test_agent_searches_and_stores_only_cited_sources(user_client, thread, model, web):
    model.search("moon", "sun")
    model.reply("The Sun is 150 million km away [2].")

    result = events(ask(user_client, thread, "How far?"))

    assert [e["type"] for e in result] == [
        "thinking", "search", "results", "search", "results", "thinking", "done",
    ]
    assert result[1]["query"] == "moon"
    question, answer = result[-1]["messages"]
    assert question["sources"] == []
    assert answer["activity"] == [{"query": "moon", "count": 1}, {"query": "sun", "count": 2}]
    assert answer["sources"] == [{"id": 2, "title": "Sun", "url": "https://sun.example"}]

    call, first, second = model.bodies()[1]["messages"][-3:]
    assert [c["id"] for c in call["tool_calls"]] == ["c0", "c1"]
    assert [first["tool_call_id"], second["tool_call_id"]] == ["c0", "c1"]
    # The Moon page keeps its number when it is found again.
    assert [r["id"] for r in json.loads(first["content"])] == [1]
    assert [r["id"] for r in json.loads(second["content"])] == [2, 1]


def test_tool_problems_are_reported_to_the_model(user_client, thread, model, web):
    web["broken"] = SearchError()
    model.search("broken", "", "nothing")
    model.reply("Sorry")

    result = events(ask(user_client, thread))

    assert "search_failed" in [e["type"] for e in result]
    activity = result[-1]["messages"][1]["activity"]
    assert activity == [{"query": "broken", "count": None}, {"query": "nothing", "count": 0}]
    contents = [m["content"] for m in model.bodies()[1]["messages"][-3:]]
    assert contents == [
        "Error: the search failed", 'Error: call web_search with {"query": "..."}', "No results",
    ]
    assert result[-1]["type"] == "done"


@pytest.mark.parametrize("limit", ["MAX_STEPS", "MAX_SEARCHES", "MAX_TOKENS"])
def test_limits_force_an_answer(user_client, thread, model, web, monkeypatch, limit):
    monkeypatch.setattr(agent, limit, 2)
    for _ in range(4):
        model.search("moon")
        model.replies[-1]["usage"] = {"prompt_tokens": 1, "completion_tokens": 0}
        if len(model.replies) == (2 if limit == "MAX_STEPS" else 3):
            model.replies[-1] = {"choices": [{"message": {"content": "Final"}}]}
            break

    result = events(ask(user_client, thread))

    assert result[-1]["messages"][1]["content"] == "Final"
    assert [b["tool_choice"] for b in model.bodies()][-1] == "none"
    assert all(b["tool_choice"] == "auto" for b in model.bodies()[:-1])


def test_parallel_calls_cannot_exceed_the_search_limit(user_client, thread, model, web, monkeypatch):
    monkeypatch.setattr(agent, "MAX_SEARCHES", 1)
    model.search("moon", "sun")
    model.reply("Done")

    result = events(ask(user_client, thread))

    assert [e["query"] for e in result if e["type"] == "search"] == ["moon"]


def test_time_limit(user_client, thread, model, monkeypatch, repo):
    async def slow(config, body):
        await asyncio.sleep(5)

    monkeypatch.setattr(agent, "MAX_SECONDS", 0.05)
    monkeypatch.setattr(completions, "chat_completion", slow)

    assert "took too long" in events(ask(user_client, thread))[-1]["message"]
    assert repo.entitlement["credits"] == 5


def test_each_run_costs_one_credit(user_client, thread, model, web, repo):
    model.search("moon")
    model.reply("Done")

    result = events(ask(user_client, thread))

    assert result[-1]["credits"] == 4
    assert repo.entitlement["credits"] == 4
    assert repo.refunds == []


def test_usage_is_recorded_for_every_model_call(user_client, thread, model, web, repo):
    model.search("moon")
    model.replies[-1]["usage"] = {
        "prompt_tokens": 100, "completion_tokens": 20, "prompt_tokens_details": {"cached_tokens": 40},
    }
    model.reply("Done")

    ask(user_client, thread)

    first, second = repo.usage
    assert first["run_id"] == second["run_id"]
    assert (first["thread_id"], first["provider"], first["model"]) == (thread["id"], "groq", "llama")
    assert (first["input_tokens"], first["output_tokens"], first["cached_tokens"]) == (100, 20, 40)
    assert (second["input_tokens"], second["output_tokens"], second["cached_tokens"]) == (0, 0, 0)


def test_same_question_in_a_new_thread_uses_the_cache(user_client, thread, model, repo):
    model.reply("Cached answer")
    other = user_client.post("/threads", json={"title": "b", "provider": "groq", "model": "llama"}).json()

    ask(user_client, thread)
    result = events(ask(user_client, other))

    assert result[-1]["messages"][1]["content"] == "Cached answer"
    assert len(model.requests) == 1
    assert [u["cache_hit"] for u in repo.usage] == [False, True]


def test_bookkeeping_failures_do_not_fail_the_run(user_client, thread, model, repo, monkeypatch):
    async def broken(*args):
        raise RuntimeError("down")

    for method in ("get_cached_response", "save_cached_response", "get_price", "add_usage"):
        monkeypatch.setattr(repo, method, broken)
    model.reply("Fine")

    assert events(ask(user_client, thread))[-1]["type"] == "done"


def test_no_credits_means_no_model_call(user_client, thread, model, repo):
    repo.entitlement["credits"] = 0

    assert ask(user_client, thread).status_code == 402
    assert model.requests == []


def test_missing_provider_key_costs_nothing(user_client, thread, repo):
    user_client.delete("/providers/groq")

    response = ask(user_client, thread)

    assert response.status_code == 400
    assert response.json()["detail"] == "Add an API key for Groq first"
    assert repo.entitlement["credits"] == 5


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
def test_provider_failure_stores_nothing_and_refunds(user_client, thread, model, repo, queue, detail):
    queue(model)

    result = events(ask(user_client, thread))

    assert result[-1]["type"] == "error"
    assert detail in result[-1]["message"]
    assert result[-1]["credits"] == 5
    assert len(model.requests) == 1
    assert repo.messages == []


def test_failure_after_a_search_is_not_refunded(user_client, thread, model, web, repo):
    model.search("moon")
    model.fail(500)

    result = events(ask(user_client, thread))

    assert result[-1]["type"] == "error"
    assert result[-1]["credits"] == 4
    assert repo.refunds == []


def test_our_own_failure_is_refunded_without_details(user_client, thread, model, web, repo, monkeypatch):
    async def broken(*args):
        raise RuntimeError("database password is hunter2")

    monkeypatch.setattr(repo, "add_messages", broken)
    model.search("moon")
    model.reply("Done")

    result = events(ask(user_client, thread))

    assert result[-1] == {
        "type": "error", "message": "Something went wrong. Your credit was returned.", "credits": 5,
    }


def test_thread_can_be_used_again_after_any_outcome(user_client, thread, model, repo):
    model.fail(500)
    model.reply("Works")
    ask(user_client, thread)
    assert events(ask(user_client, thread))[-1]["type"] == "done"

    repo.entitlement["credits"] = 0
    assert ask(user_client, thread).status_code == 402
    assert runs._active_threads == set()


def test_second_question_waits_for_the_first(user_client, thread, model, repo):
    runs._active_threads.add(thread["id"])
    try:
        assert ask(user_client, thread).status_code == 409
    finally:
        runs._active_threads.clear()
    assert repo.entitlement["credits"] == 5


async def test_run_is_saved_when_the_client_disconnects(user_client, thread, model, repo, settings):
    model.reply("Saved anyway")
    user = main.app.dependency_overrides[main.get_current_user]()
    body = runs.SendMessageRequest(content="Hello")

    await runs.send_message(body, thread, user, settings, repo, None)  # the stream is never read
    await asyncio.gather(*runs._tasks)

    assert [m["content"] for m in repo.messages] == ["Hello", "Saved anyway"]


async def test_quiet_streams_are_kept_alive(monkeypatch):
    monkeypatch.setattr(runs, "PING_SECONDS", 0.01)
    queue = asyncio.Queue()
    stream = runs._stream(queue)

    assert await anext(stream) == ": ping\n\n"
    queue.put_nowait({"type": "done"})
    assert "done" in await anext(stream)


def test_message_length_is_limited(user_client, thread):
    assert ask(user_client, thread, "").status_code == 422
    assert ask(user_client, thread, "x" * 20_001).status_code == 422


def test_search_needs_a_key(settings):
    assert search_dep(settings) is None
    assert search_dep(settings.model_copy(update={"brave_api_key": "key"})) is not None
