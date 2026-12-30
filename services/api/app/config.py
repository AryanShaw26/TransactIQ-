from datetime import datetime
from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql+psycopg://transactiq:transactiq@postgres:5432/transactiq"
    test_database_url: str = "postgresql+psycopg://transactiq:transactiq@postgres:5432/transactiq_test"
    db_pool_size: int = 5
    db_max_overflow: int = 5
    jwt_secret: SecretStr
    jwt_issuer: str = "transactiq"
    jwt_audience: str = "transactiq-web"
    jwt_access_minutes: int = 15
    session_max_hours: int = 24
    verify_token_hours: int = 24
    reset_token_minutes: int = 60
    require_email_verification: bool = False
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "none"] = "lax"
    cors_origins: str = "http://localhost:5173"
    app_base_url: str = "http://localhost:5173"
    smtp_host: str = "mailpit"
    smtp_port: int = 1025
    mail_from: str = "no-reply@transactiq.local"
    data_mode: Literal["mock", "live"] = "mock"
    kafka: str = "redpanda:9092"
    kafka_security_protocol: str = "PLAINTEXT"
    kafka_sasl_mechanism: str = "PLAIN"
    kafka_sasl_username: str | None = None
    kafka_sasl_password: SecretStr | None = None
    kafka_ssl_ca_location: str | None = None
    redis_url: str = "redis://redis:6379"
    raw_partitions: int = 12
    model_path: str = "ml/models/transactiq_v1.joblib"
    rules_config: str = "services/scorer/rules.yaml"
    sim_seed: int = 42
    simulator_url: str = "http://simulator:8002"
    mock_seed: int = 42
    mock_anchor: datetime | None = None
    argon2_time_cost: int = 3
    argon2_memory_kib: int = 65536
    argon2_parallelism: int = 4
    log_level: str = "INFO"
    trusted_proxy: bool = False

    @model_validator(mode="after")
    def _safe_config(self) -> "Settings":
        secret = self.jwt_secret.get_secret_value()
        if len(secret) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters")
        if self.environment == "production":
            if "change-me" in secret:
                raise ValueError("JWT_SECRET is a placeholder")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production")
            if self.cookie_samesite != "none":
                raise ValueError("COOKIE_SAMESITE must be none in production for cross-origin Vercel/Render cookies")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
