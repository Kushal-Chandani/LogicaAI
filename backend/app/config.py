from functools import lru_cache

from pydantic import AnyHttpUrl, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    frontend_url: AnyHttpUrl = "http://localhost:3000"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    backend_url: AnyHttpUrl = "http://localhost:8000"

    supabase_url: AnyHttpUrl
    supabase_anon_key: str
    supabase_jwks_url: AnyHttpUrl | None = None
    supabase_service_role_key: str

    stripe_secret_key: str
    stripe_webhook_secret: str
    stripe_price_id: str

    logicaai_coupon_code: str = "SID_DRDROID"
    logicaai_initial_credits: int = Field(default=5, ge=1)


@lru_cache
def get_settings() -> Settings:
    return Settings()
