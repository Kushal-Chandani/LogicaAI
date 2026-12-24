import pytest

KEY = "gsk_secret_key_1234"


def listed(client, provider):
    response = client.get("/providers")
    assert KEY not in response.text
    return next(p for p in response.json() if p["id"] == provider)


def test_requires_login(client):
    assert client.get("/providers").status_code == 401
    assert client.put("/providers/groq", json={"model": "m", "api_key": KEY}).status_code == 401
    assert client.delete("/providers/groq").status_code == 401


def test_lists_all_providers_before_setup(user_client):
    providers = user_client.get("/providers").json()

    assert [p["id"] for p in providers] == ["groq", "openrouter", "nvidia", "custom"]
    assert not any(p["configured"] for p in providers)


def test_saved_key_is_encrypted_and_never_returned(user_client, groq, repo):
    row = repo.provider_keys["user-1", "groq"]

    assert KEY not in str(row)
    assert "encrypted_key" not in listed(user_client, "groq")
    assert listed(user_client, "groq") == {
        "id": "groq",
        "name": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        "model": "llama",
        "key_hint": "1234",
        "configured": True,
    }


def test_model_can_change_without_entering_the_key_again(user_client, groq, repo):
    encrypted = repo.provider_keys["user-1", "groq"]["encrypted_key"]

    assert user_client.put("/providers/groq", json={"model": "other"}).status_code == 204

    assert listed(user_client, "groq")["model"] == "other"
    assert repo.provider_keys["user-1", "groq"]["encrypted_key"] == encrypted


def test_first_save_needs_a_key(user_client):
    response = user_client.put("/providers/groq", json={"model": "m"})

    assert response.status_code == 400
    assert response.json()["detail"] == "API key is required"


def test_builtin_provider_url_cannot_be_changed(user_client):
    body = {"model": "m", "api_key": KEY, "base_url": "https://evil.example"}
    user_client.put("/providers/groq", json=body)

    assert listed(user_client, "groq")["base_url"] == "https://api.groq.com/openai/v1"


@pytest.mark.parametrize("url", [None, "http://api.example.com", "https://169.254.169.254/latest"])
def test_custom_endpoint_must_be_a_public_https_url(user_client, url):
    body = {"model": "m", "api_key": KEY, "base_url": url}

    assert user_client.put("/providers/custom", json=body).status_code == 400


def test_stored_key_is_not_reused_for_a_new_custom_url(user_client):
    body = {"model": "m", "api_key": KEY, "base_url": "https://one.example/v1/"}
    assert user_client.put("/providers/custom", json=body).status_code == 204
    assert listed(user_client, "custom")["base_url"] == "https://one.example/v1"

    body = {"model": "m", "base_url": "https://two.example/v1"}
    assert user_client.put("/providers/custom", json=body).status_code == 400


def test_unknown_provider_and_bad_key_are_rejected(user_client):
    assert user_client.put("/providers/nope", json={"model": "m", "api_key": KEY}).status_code == 422
    assert user_client.put("/providers/groq", json={"model": "m", "api_key": "a\nb"}).status_code == 400


def test_delete_key(user_client, groq):
    assert user_client.delete("/providers/groq").status_code == 204
    assert not listed(user_client, "groq")["configured"]
