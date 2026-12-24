from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api_keys import router as api_keys_router
from app.auth import AuthUser, get_current_user
from app.billing import router as billing_router, stripe_webhook_alias
from app.config import get_settings
from app.openai_api import router as openai_router
from app.providers import router as providers_router
from app.reports import router as reports_router
from app.runs import router as runs_router
from app.supabase_repo import SupabaseRepository, repo_dep
from app.threads import router as threads_router
from app.usage import router as usage_router


def create_app() -> FastAPI:
    app = FastAPI(title="LogicaAI API", version="0.1.0")

    settings = get_settings()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/auth/session")
    async def session(
        user: AuthUser = Depends(get_current_user),
        repo: SupabaseRepository = Depends(repo_dep),
    ) -> dict:
        await repo.sync_profile(user.id, user.email)
        entitlement = await repo.get_entitlement(user.id)
        return {"user": {"id": user.id, "email": user.email}, "entitlement": entitlement}

    app.include_router(billing_router)
    app.include_router(providers_router)
    app.include_router(threads_router)
    app.include_router(runs_router)
    app.include_router(usage_router)
    app.include_router(reports_router)
    app.include_router(api_keys_router)
    app.include_router(openai_router)
    app.add_api_route("/api/webhooks/stripe", stripe_webhook_alias, methods=["POST"], tags=["billing"])
    return app


app = create_app()
