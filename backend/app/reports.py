import asyncio
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.auth import AuthUser, get_current_user
from app.pdf import render_report
from app.supabase_repo import SupabaseRepository, repo_dep
from app.threads import get_own_thread

router = APIRouter(tags=["reports"])


def report_sections(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pair every answer with the question before it."""
    return [
        {"question": question["content"], "answer": answer["content"], "sources": answer["sources"]}
        for question, answer in zip(messages, messages[1:], strict=False)
        if question["role"] == "user" and answer["role"] == "assistant"
    ]


@router.post("/threads/{thread_id}/reports", status_code=status.HTTP_201_CREATED)
async def create_report(
    thread: dict = Depends(get_own_thread),
    user: AuthUser = Depends(get_current_user),
    repo: SupabaseRepository = Depends(repo_dep),
) -> dict:
    sections = report_sections(await repo.list_messages(user.id, thread["id"]))
    if not sections:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ask a question first, then create a report")
    return await repo.create_report(user.id, thread["id"], thread["title"], sections)


@router.get("/reports")
async def list_reports(
    user: AuthUser = Depends(get_current_user), repo: SupabaseRepository = Depends(repo_dep)
) -> list[dict]:
    return await repo.list_reports(user.id)


@router.get("/reports/{report_id}/pdf")
async def download_report(
    report_id: UUID,
    user: AuthUser = Depends(get_current_user),
    repo: SupabaseRepository = Depends(repo_dep),
) -> Response:
    report = await repo.get_report(user.id, str(report_id))
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found")
    # Rendering is CPU work, so it must not block the event loop.
    pdf = await asyncio.to_thread(render_report, report)
    return Response(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="report-{report_id}.pdf"',
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/reports/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_report(
    report_id: UUID,
    user: AuthUser = Depends(get_current_user),
    repo: SupabaseRepository = Depends(repo_dep),
) -> None:
    await repo.delete_report(user.id, str(report_id))
