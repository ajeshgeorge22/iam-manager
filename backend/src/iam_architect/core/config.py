from functools import lru_cache
from typing import Literal, Self

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from environment variables. Nothing secret has a default."""

    model_config = SettingsConfigDict(extra="ignore")

    # "production" refuses to start with settings that are only acceptable on one developer machine.
    environment: Literal["local", "production"] = "local"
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
    # Folder with extra certificate authorities (*.crt), for example the cluster's own.
    trust_dir: str | None = None

    # Organisations to register at start, as JSON: {"slug": "Name"}. Sample agents and documents are for the lab.
    organizations: dict[str, str] = {"northstar": "Northstar Retail Group", "contoso": "Contoso Outfitters (isolation test)"}
    sample_data: bool = True
    policy_owner: str = "northstar"
    spiffe_trust_domain: str = "northstar.example"
    allow_scripted_model: bool = False

    # Maintenance jobs
    retention_days: int = 0  # 0 keeps closed requests forever
    anchor_key_file: str | None = None
    anchor_dir: str | None = None
    directory_url: str | None = None  # Keycloak realm, for example https://identity.example.com/realms/northstar
    directory_client_id: str = "iam-architect-directory"
    directory_scope: str = "kc-admin-api"  # Keycloak gives the admin address only to tokens that asked for it
    directory_client_secret: SecretStr | None = None

    @model_validator(mode="after")
    def _safe_for_production(self) -> Self:
        if self.environment != "production":
            return self
        problems = []
        for name in ("oidc_issuer", "oidc_jwks_url", "opa_url", "promoter_url", "sandbox_url", "directory_url"):
            value = getattr(self, name)
            if value and not value.startswith("https://"):
                problems.append(f"{name.upper()} must use https")
        for name in ("database_url", "checkpoint_url"):
            secret = getattr(self, name)
            if secret and "sslmode=verify-full" not in secret.get_secret_value():
                problems.append(f"{name.upper()} must contain sslmode=verify-full")
        if not self.redis_url.get_secret_value().startswith("rediss://"):
            problems.append("REDIS_URL must use rediss")
        for name in ("sandbox_key", "promoter_key"):
            secret = getattr(self, name)
            if secret and len(secret.get_secret_value()) < 32:
                problems.append(f"{name.upper()} must have at least 32 characters")
        if self.lab_key:
            problems.append("LAB_KEY belongs to the identity lab")
        if self.sample_data:
            problems.append("SAMPLE_DATA must be false")
        if self.llm_provider == "scripted" and not self.allow_scripted_model:
            problems.append("LLM_PROVIDER is scripted, which only returns prepared text. Set ALLOW_SCRIPTED_MODEL=true to accept that")
        if problems:
            raise ValueError("not safe for production: " + "; ".join(problems))
        return self


@lru_cache
def settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
