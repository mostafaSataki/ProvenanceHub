"""Platform configuration and environment settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Platform application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Environment
    PLATFORM_ENV: Literal["development", "test", "production"] = "development"
    DEBUG: bool = True
    APP_NAME: str = "ProvenanceHub Platform"
    API_V1_STR: str = "/api/v1"

    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8336

    # PostgreSQL Database
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://postgres:postgres_dev_secret@localhost:5432/platform_db",
        description="Async SQLAlchemy database connection URL",
    )
    DATABASE_SYNC_URL: str = Field(
        default="postgresql://postgres:postgres_dev_secret@localhost:5432/platform_db",
        description="Sync database connection URL for Alembic migrations",
    )
    DB_ECHO: bool = False
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20

    # Object Storage (RustFS / Generic S3)
    S3_ENDPOINT_URL: str = "http://localhost:9000"
    S3_PUBLIC_ENDPOINT_URL: str | None = None
    S3_STORAGE_PROVIDER: str = "rustfs"
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: str = ""
    S3_PUBLISHER_ACCESS_KEY_ID: str = ""
    S3_PUBLISHER_SECRET_ACCESS_KEY: str = ""
    S3_REGION: str = "us-east-1"
    S3_SECURE: bool = False
    S3_BUCKET_PLATFORM_ARTIFACTS: str = "platform-artifacts"
    S3_BUCKET_DATASETS: str = "datasets"
    S3_BUCKET_OFFICIAL_MODELS: str = "official-models"
    S3_BUCKET_EVALUATIONS: str = "evaluations"
    S3_BUCKET_MLFLOW_ARTIFACTS: str = "mlflow-artifacts"
    STORAGE_CHUNK_SIZE_BYTES: int = 8 * 1024 * 1024  # 8 MB chunk size for streaming checksum calculation
    STORAGE_ALLOWED_BROWSER_BUCKETS: list[str] = [
        "official-models",
        "platform-artifacts",
        "datasets",
        "evaluations",
        "mlflow-artifacts",
    ]

    # MLflow
    MLFLOW_TRACKING_URI: str = "http://localhost:5000"

    # lakeFS
    LAKEFS_ENDPOINT_URL: str = "http://localhost:8005"
    LAKEFS_ACCESS_KEY_ID: str = "lakefs_access_key"
    LAKEFS_SECRET_ACCESS_KEY: str = "lakefs_secret_key"

    # GitLab
    GITLAB_ENDPOINT_URL: str = "http://localhost:8929"
    GITLAB_API_TOKEN: str | None = None

    # Authentication & Identity (Keycloak / OIDC / LDAP)
    AUTH_ENABLED: bool = True
    AUTH_PROVIDER: str = "keycloak"
    KEYCLOAK_ENDPOINT_URL: str = "http://localhost:8080"
    KEYCLOAK_REALM: str = "provenance-hub"
    KEYCLOAK_CLIENT_ID: str = "platform-api"
    KEYCLOAK_CLIENT_SECRET: str | None = None
    JWT_SECRET_KEY: str = "dev_insecure_jwt_secret_key_change_in_production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_SECONDS: int = 3600
    OIDC_ISSUER_URL: str | None = None
    OIDC_AUDIENCE: str | None = None

    # Corporate LDAP / Active Directory
    LDAP_ENABLED: bool = False
    LDAP_SERVER_URL: str = "ldap://localhost:389"
    LDAP_BIND_DN: str = "cn=admin,dc=sovereign,dc=internal"
    LDAP_BIND_PASSWORD: str = "admin_secret"
    LDAP_USER_SEARCH_BASE: str = "ou=users,dc=sovereign,dc=internal"
    LDAP_GROUP_SEARCH_BASE: str = "ou=groups,dc=sovereign,dc=internal"

    # Model Context Protocol (MCP) Server
    MCP_ENABLED: bool = True
    MCP_PATH: str = "/api/v1/mcp"
    MCP_REQUIRE_EXPLICIT_SCOPE: bool = True
    MCP_ALLOW_GOVERNANCE_MUTATIONS: bool = False
    MCP_AUDIT_READS: bool = True
    MCP_PRESIGNED_URL_TTL_SECONDS: int = 300
    MCP_ALLOWED_ORIGINS: list[str] = [
        "http://localhost:3336",
        "http://127.0.0.1:3336",
        "http://localhost:8336",
        "http://127.0.0.1:8336",
    ]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
