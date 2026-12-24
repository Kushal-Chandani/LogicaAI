import io
import time
from uuid import uuid4

import pytest
from pypdf import PdfReader

from app import main
from app.auth import AuthUser, get_current_user
from app.pdf import render_report
from app.reports import report_sections

SOURCE = {"id": 1, "title": "Moon facts", "url": "https://moon.example/facts"}


def render(answer="Answer", question="Question", title="Title", sources=()):
    section = {"question": question, "answer": answer, "sources": list(sources)}
    report = {"title": title, "created_at": "2026-12-24T21:19:38.469127+00:00", "sections": [section]}
    return PdfReader(io.BytesIO(render_report(report)))


def text(reader):
    return "\n".join(page.extract_text() for page in reader.pages)


@pytest.fixture
def chat(thread, repo):
    """A thread with one finished answer."""
    repo.messages += [
        {"user_id": "user-1", "thread_id": thread["id"], "role": role, "content": content, "sources": sources}
        for role, content, sources in [("user", "How far?", []), ("assistant", "384,400 km [1].", [SOURCE])]
    ]
    return thread


def create(client, thread):
    return client.post(f"/threads/{thread['id']}/reports")


def test_report_can_be_created_listed_downloaded_and_deleted(user_client, chat):
    created = create(user_client, chat)
    report = created.json()

    assert created.status_code == 201
    assert report["title"] == "First question"
    assert "sections" not in report
    assert user_client.get("/reports").json() == [report]

    pdf = user_client.get(f"/reports/{report['id']}/pdf")
    assert pdf.headers["content-type"] == "application/pdf"
    assert "attachment" in pdf.headers["content-disposition"]
    content = text(PdfReader(io.BytesIO(pdf.content)))
    for expected in ("First question", "How far?", "384,400 km [1].", "Moon facts"):
        assert expected in content

    assert user_client.delete(f"/reports/{report['id']}").status_code == 204
    assert user_client.get(f"/reports/{report['id']}/pdf").status_code == 404


def test_report_does_not_change_with_the_chat(user_client, chat, repo):
    report = create(user_client, chat).json()
    user_client.delete(f"/threads/{chat['id']}")
    repo.messages.clear()

    pdf = user_client.get(f"/reports/{report['id']}/pdf")

    assert "384,400 km" in text(PdfReader(io.BytesIO(pdf.content)))


def test_creating_a_report_costs_no_credit(user_client, chat, repo, model):
    create(user_client, chat)
    assert repo.entitlement["credits"] == 5
    assert model.requests == []


def test_empty_chat_has_no_report(user_client, thread):
    response = create(user_client, thread)
    assert response.status_code == 400
    assert response.json()["detail"] == "Ask a question first, then create a report"


def test_requires_login(client):
    assert client.get("/reports").status_code == 401
    assert client.get(f"/reports/{uuid4()}/pdf").status_code == 401
    assert client.post(f"/threads/{uuid4()}/reports").status_code == 401
    assert client.delete(f"/reports/{uuid4()}").status_code == 401


def test_other_users_cannot_reach_a_report(user_client, chat, repo):
    report = create(user_client, chat).json()
    main.app.dependency_overrides[get_current_user] = lambda: AuthUser(id="user-2")

    assert create(user_client, chat).status_code == 404
    assert user_client.get("/reports").json() == []
    assert user_client.get(f"/reports/{report['id']}/pdf").status_code == 404
    user_client.delete(f"/reports/{report['id']}")
    assert report["id"] in repo.reports


def test_incomplete_history_is_paired_correctly():
    def message(role, content):
        return {"role": role, "content": content, "sources": []}

    # Long chats load only their newest messages, which may start with an answer.
    messages = [message("assistant", "cut"), message("user", "q"), message("assistant", "a"), message("user", "open")]

    assert report_sections(messages) == [{"question": "q", "answer": "a", "sources": []}]


def test_simple_markdown_is_formatted():
    content = text(render("## Heading\n\nSome **bold** text\n- first\n  * second\n1. numbered\n2 * 3 ** 4"))

    for expected in ("Heading", "Some bold text", "• first", "• second", "1. numbered", "2 * 3 ** 4"):
        assert expected in content
    assert "##" not in content


def test_unicode_text_and_metadata():
    reader = render("Größe: 5 µm, Привет, Ελλάδα, “quotes” €", title="Über Zürich")

    assert "Größe: 5 µm, Привет, Ελλάδα, “quotes” €" in text(reader)
    assert reader.metadata.title == "Über Zürich"
    assert "24 December 2026" in text(reader)


def test_sources_are_links():
    page = render(sources=[SOURCE]).pages[0]
    links = {a.get_object()["/A"]["/URI"] for a in page["/Annots"]}
    assert links == {"https://moon.example/facts"}


@pytest.mark.parametrize(
    "answer",
    [
        "x" * 5000,
        "- " + "https://example.com/" + "a" * 3000,
        "**" + "bold " * 2000 + "**",
        "中文 العربية 🙂",
        "\x00\x07 control\r\nline\ttab",
        "**",
        "#",
        " " * 200 + "- deep",
        "{nb} <b>html</b> \\n %s",
    ],
)
def test_unusual_text_does_not_break_rendering(answer):
    assert len(render(answer, question=answer, title=answer[:200], sources=[SOURCE]).pages) >= 1


def test_long_reports_get_numbered_pages_in_reasonable_time():
    section = {"question": "Question", "answer": "A sentence of text. " * 200, "sources": [SOURCE]}
    report = {"title": "Long", "created_at": "2026-12-24T00:00:00+00:00", "sections": [section] * 50}

    start = time.perf_counter()
    reader = PdfReader(io.BytesIO(render_report(report)))
    elapsed = time.perf_counter() - start

    assert f"Page 2 of {len(reader.pages)}" in reader.pages[1].extract_text()
    assert elapsed < 20
