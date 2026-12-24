def test_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_session_requires_login(client, repo):
    assert client.get("/auth/session").status_code == 401
    assert repo.synced == []


def test_session_syncs_profile_and_returns_entitlement(user_client, repo):
    response = user_client.get("/auth/session")

    assert response.status_code == 200
    assert response.json() == {
        "user": {"id": "user-1", "email": "a@example.com"},
        "entitlement": {"user_id": "user-1", "credits": 5, "status": "active"},
    }
    assert repo.synced == [("user-1", "a@example.com")]
