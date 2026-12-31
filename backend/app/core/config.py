import os
import re
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
AUTH_ENV = (
    Path(os.environ.get("LOCALAPPDATA", Path.home())) / "DocuMind-AI" / "auth.env"
)
API_PREFIX = "/api/v1"
HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def valid_host(host: str) -> bool:
    return len(host) <= 253 and all(HOST.fullmatch(part) for part in host.split("."))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DOCUMIND_",
        env_file=(AUTH_ENV, ENV_FILE),
        env_file_encoding="utf-8-sig",
        frozen=True,
        hide_input_in_errors=True,
    )

    environment: Literal["development", "test", "production"] = "development"
    allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost")
    allowed_origins: tuple[str, ...] = (
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    )
    max_body_bytes: int = Field(262144, ge=1, le=1048576)
    storage_dir: Path = AUTH_ENV.parent / "documents"
    extraction_worker: bool = True
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: SecretStr | None = None
    llm_model: str = Field("gpt-4o-mini", min_length=1, max_length=180)
    llm_temperature: float = Field(0.1, ge=0, le=2)
    llm_max_tokens: int = Field(700, ge=64, le=4096)
    llm_context_tokens: int = Field(8192, ge=2048, le=100000)
    llm_timeout: int = Field(90, ge=5, le=300)
    llm_stream: bool = True
    llm_format: Literal["json_schema", "json_object", "text"] = "json_schema"
    llm_local: bool = False
    rag_top_k: int = Field(6, ge=2, le=12)
    rag_min_cosine: float = Field(0.78, ge=-1, le=1)
    rag_min_rerank: float = Field(-6, ge=-100, le=100)
    chat_per_minute: int = Field(10, ge=1, le=120)

    @model_validator(mode="after")
    def provider_settings(self):
        url = urlsplit(self.llm_base_url)
        local = url.hostname in {"localhost", "127.0.0.1", "::1"}
        if (
            not url.hostname
            or url.username is not None
            or url.query
            or url.fragment
            or (self.llm_local and not local)
            or (url.scheme != "https" and not (self.llm_local and url.scheme == "http"))
            or self.llm_context_tokens - self.llm_max_tokens < 1600
        ):
            raise ValueError("Invalid provider URL or context window.")
        return self

    search_top_k: int = Field(8, ge=1, le=20)
    search_min_similarity: float = Field(0.72, ge=-1, le=1)
    search_candidates: int = Field(40, ge=20, le=100)
    search_rrf_k: int = Field(60, ge=1, le=1000)
    search_rerank_count: int = Field(12, ge=1, le=32)
    reranker_dir: Path = AUTH_ENV.parent / "models" / "mmarco"
    chunk_size: int = Field(320, ge=32, le=480)
    chunk_overlap: int = Field(48, ge=0, le=240)
    embedding_batch_size: int = Field(8, ge=1, le=32)
    embedding_dir: Path = AUTH_ENV.parent / "models" / "multilingual-e5-small"
    classifier_path: Path = AUTH_ENV.parent / "models" / "classifier.json"
    classification_threshold: float = Field(0.45, ge=0, le=1)
    admin_id: UUID | None = None
    storage_quota_bytes: int = Field(1073741824, ge=1, le=10**13)
    max_upload_bytes: int = Field(10485760, ge=1, le=52428800)
    upload_timeout_seconds: int = Field(90, ge=1, le=600)
    body_timeout_seconds: float = Field(10, ge=0.1, le=60)
    requests_per_minute: int = Field(60, ge=1, le=10000)
    health_per_minute: int = Field(180, ge=1, le=10000)
    auth_per_minute: int = Field(12, ge=1, le=120)
    jwt_secret: SecretStr | None = Field(None, min_length=43)
    access_minutes: int = Field(30, ge=1, le=60)
    max_clients: int = Field(4096, ge=1, le=50000)
    log_level: Literal["INFO", "WARNING", "ERROR"] = "INFO"
    db_host: str = Field("127.0.0.1", min_length=1)
    db_port: int = Field(5432, ge=1, le=65535)
    db_name: str = Field("documind_ai", min_length=1)
    db_user: str = "documind_user"
    db_password: SecretStr | None = None
    db_migration_password: SecretStr | None = None
    db_passfile: Path | None = None

    @field_validator("jwt_secret")
    @classmethod
    def validate_key(cls, value):
        if value is not None and len(value.get_secret_value().strip()) < 43:
            raise ValueError("Generate a random JWT signing key.")
        return value

    @field_validator("storage_dir")
    @classmethod
    def private_path(cls, value: Path) -> Path:
        if not value.is_absolute() or value.resolve().is_relative_to(
            ENV_FILE.parents[1] / "frontend"
        ):
            raise ValueError(
                "Use an absolute, private storage directory outside the frontend."
            )
        return value.resolve()

    @field_validator("allowed_hosts")
    @classmethod
    def check_hosts(cls, hosts: tuple[str, ...]) -> tuple[str, ...]:
        if not hosts or not all(valid_host(host) for host in hosts):
            raise ValueError("Use explicit lowercase hostnames without ports.")
        return hosts

    @field_validator("allowed_origins")
    @classmethod
    def check_origins(cls, origins: tuple[str, ...]) -> tuple[str, ...]:
        for origin in origins:
            parts = urlsplit(origin)
            host = parts.hostname or ""
            port = f":{parts.port}" if parts.port else ""
            if (
                parts.scheme not in ("http", "https")
                or not valid_host(host)
                or origin != f"{parts.scheme}://{host}{port}"
            ):
                raise ValueError("Specify exact HTTP(S) origins without paths.")
        return origins

    @model_validator(mode="after")
    def production_policy(self):
        if self.chunk_overlap * 2 > self.chunk_size:
            raise ValueError("Overlap must not exceed half the chunk size.")
        if self.environment == "production" and not self.jwt_secret:
            raise ValueError("Set DOCUMIND_JWT_SECRET before starting production.")
        if self.environment == "production" and any(
            not origin.startswith("https://") for origin in self.allowed_origins
        ):
            raise ValueError("Production requires HTTPS origins or an empty list.")
        return self
