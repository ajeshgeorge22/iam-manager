from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from environment variables. Nothing secret has a default."""

    model_config = SettingsConfigDict(extra="ignore")

    service_name: str = "api"
    log_level: str = "INFO"

    database_url: SecretStr
    checkpoint_url: SecretStr | None = None
    redis_url: SecretStr

    opa_url: str = "http://opa:8181"
    promoter_url: str = "http://promoter:8000"
    sandbox_url: str = "http://sandbox-runner:8000"
    keycloak_url: str = "http://keycloak:8080"
    lab_url: str = "http://lab-runner:8000"
    lab_key: SecretStr | None = None
    sandbox_key: SecretStr | None = None
    promoter_key: SecretStr | None = None

    oidc_issuer: str = "http://localhost:8080/realms/northstar"
    oidc_jwks_url: str = "http://keycloak:8080/realms/northstar/protocol/openid-connect/certs"
    oidc_audience: str = "iam-architect-api"

    llm_provider: Literal["scripted", "anthropic"] = "scripted"
    llm_model: str = "claude-opus-5-6"
    # Slows scripted agents slightly so that parallel work is visible in the interface.
    scripted_delay_seconds: float = 0.0

    run_cost_limit_usd: float = 5.0
    run_token_limit: int = 600_000
    run_time_limit_seconds: int = 1800

    approval_request_hours: int = 24 * 7
    approval_valid_hours: int = 72
    requests_per_hour: int = 30
    calls_per_minute: int = 300

    otlp_endpoint: str | None = None
    policies_dir: str = "/app/policies"


@lru_cache
def settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
