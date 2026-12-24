from functools import lru_cache
from typing import Annotated

from pydantic import AfterValidator, AnyHttpUrl, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.crypto import parse_key

# AnyHttpUrl appends a trailing slash to bare hosts, which would produce
# "//path" when joined as f"{url}/path".
BaseUrl = Annotated[AnyHttpUrl, AfterValidator(lambda url: str(url).rstrip("/"))]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    frontend_url: BaseUrl = "http://localhost:3000"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    backend_url: BaseUrl = "http://localhost:8000"

    supabase_url: BaseUrl
    supabase_anon_key: str
    supabase_jwks_url: BaseUrl | None = None
    supabase_service_role_key: str

    stripe_secret_key: str
    stripe_webhook_secret: str
    stripe_price_id: str

    logicaai_coupon_code: str = "SID_DRDROID"
    logicaai_initial_credits: int = Field(default=5, ge=1)
    logicaai_encryption_key: str = Field(repr=False)

    brave_api_key: str | None = Field(default=None, repr=False)

    @field_validator("logicaai_encryption_key")
    @classmethod
    def check_encryption_key(cls, value: str) -> str:
        parse_key(value)
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
