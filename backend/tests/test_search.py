import pytest

from app.search import SearchError, brave_search


async def test_results_are_cleaned(mock_http):
    requests = mock_http(
        200,
        {
            "web": {
                "results": [
                    {"title": "A &amp; B", "url": "https://a.example", "description": "<strong>Hot</strong> news"},
                    {"title": "Bad", "url": "javascript:alert(1)", "description": ""},
                    {"url": "http://b.example"},
                ]
            }
        },
    )

    results = await brave_search("brave-key")("some query")

    assert results == [
        {"title": "A & B", "url": "https://a.example", "snippet": "Hot news"},
        {"title": "http://b.example", "url": "http://b.example", "snippet": ""},
    ]
    assert requests[0].url.params["q"] == "some query"
    assert requests[0].headers["x-subscription-token"] == "brave-key"


async def test_no_results(mock_http):
    mock_http(200, {"query": {}})
    assert await brave_search("k")("x") == []


@pytest.mark.parametrize(("status", "body"), [(429, {}), (500, {}), (200, []), (200, None)])
async def test_failures_raise_search_error(mock_http, status, body):
    mock_http(status, body)
    with pytest.raises(SearchError):
        await brave_search("k")("x")
