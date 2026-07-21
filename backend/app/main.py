from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auth import AuthUser, get_current_user
from app.billing import router as billing_router, stripe_webhook_alias
from app.config import Settings, get_settings
from app.supabase_repo import SupabaseRepository, get_repository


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
        settings: Settings = Depends(get_settings),
    ) -> dict:
        repo: SupabaseRepository = get_repository(settings)
        await repo.sync_profile(user.id, user.email)
        entitlement = await repo.get_entitlement(user.id)
        return {"user": {"id": user.id, "email": user.email}, "entitlement": entitlement}

    app.include_router(billing_router)
    app.add_api_route("/api/webhooks/stripe", stripe_webhook_alias, methods=["POST"], tags=["billing"])
    return app


app = create_app()
