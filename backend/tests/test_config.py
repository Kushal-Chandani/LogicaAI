import pytest

from app.config import Settings


@pytest.mark.parametrize("url", ["https://example.supabase.co", "https://example.supabase.co/"])
def test_base_urls_have_no_trailing_slash(monkeypatch, url):
    monkeypatch.setenv("SUPABASE_URL", url)
    monkeypatch.setenv("FRONTEND_URL", "http://localhost:3000/")

    settings = Settings(_env_file=None)

    assert f"{settings.supabase_url}/auth" == "https://example.supabase.co/auth"
    assert f"{settings.frontend_url}/paywall" == "http://localhost:3000/paywall"


def test_invalid_url_is_rejected(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "not-a-url")

    with pytest.raises(ValueError):
        Settings(_env_file=None)


@pytest.mark.parametrize(
    ("origin", "allowed"),
    [
        ("http://localhost:3000", True),
        ("http://127.0.0.1:3000", True),
        ("http://evil.example", False),
    ],
)
def test_cors_allows_only_configured_origins(client, origin, allowed):
    response = client.get("/health", headers={"Origin": origin})

    assert response.headers.get("access-control-allow-origin") == (origin if allowed else None)
