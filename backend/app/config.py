"""Central, validated application settings.

All secrets come from the environment. Production starts are rejected when
placeholder secrets or wildcard browser origins are detected.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[1]
_PROJECT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(_PROJECT_DIR / ".env", _BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Bayan Islamic Research Assistant"
    app_version: str = "7.1.1"
    app_env: str = "development"
    log_level: str = "INFO"
    docs_enabled: bool = True

    database_url: str = "postgresql+psycopg://rag_user:change-me@localhost:5432/islamic_rag"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_statement_timeout_ms: int = 30_000
    redis_url: str = "redis://localhost:6379/0"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.6-flash"
    gemini_fallback_model: str = "gemini-3.1-flash-lite"
    gemini_timeout_seconds: int = 25
    llm_enabled: bool = True
    query_planning_enabled: bool = True
    online_reranking_enabled: bool = True
    llm_verification_enabled: bool = True
    online_translation_enabled: bool = False
    offline_translation_enabled: bool = True
    translation_provider: str = "ollama"
    ollama_base_url: str = "http://host.docker.internal:11434"
    ollama_translation_model: str = "qwen3:4b-instruct"
    ollama_timeout_seconds: int = 180
    translate_source_excerpts: bool = True
    max_query_variants: int = 4
    brief_source_limit: int = 3
    detailed_source_limit: int = 6
    source_excerpt_chars: int = 900
    conversation_history_messages: int = 8

    embedding_model: str = "BAAI/bge-m3"
    embedding_device: str = "cpu"
    embedding_dim: int = 1024
    embedding_batch_size: int = 16
    reranker_enabled: bool = False
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    reranker_device: str = "cpu"
    top_k_vector: int = 60
    top_k_lexical: int = 60
    top_k_rerank: int = 20
    top_k_final: int = 6
    max_context_chars: int = 16_000
    min_relevance_score: float = 0.28
    retrieval_review_statuses: str = "reviewed,verified"

    jwt_secret: str = "replace-with-at-least-32-random-characters"  # noqa: S105 - rejected in prod
    jwt_refresh_secret: str = "replace-with-a-different-32-character-secret"  # noqa: S105
    jwt_issuer: str = "bayan-rag"
    jwt_audience: str = "bayan-web"
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    api_key_prefix: str = "bayan"
    api_key_pepper: str = "replace-with-a-private-api-key-pepper"

    access_cookie_name: str = "bayan_access"
    refresh_cookie_name: str = "bayan_refresh"
    csrf_cookie_name: str = "bayan_csrf"
    cookie_secure: bool = False
    cookie_domain: str | None = None
    cookie_samesite: str = "lax"

    cors_origins: str = "http://localhost:8080,http://127.0.0.1:8080"
    allowed_hosts: str = "localhost,127.0.0.1,testserver"
    trusted_proxy_ips: str = ""
    max_request_bytes: int = 131_072
    anonymous_chat_enabled: bool = True
    rate_limit_per_minute: int = 60
    rate_limit_auth_per_minute: int = 10
    rate_limit_chat_per_minute: int = 20

    supported_languages: str = "fa,ar,ku,en"
    cache_ttl_seconds: int = 900
    cache_max_entries: int = 512

    @property
    def cors_origin_list(self) -> list[str]:
        return [value.strip() for value in self.cors_origins.split(",") if value.strip()]

    @property
    def allowed_host_list(self) -> list[str]:
        return [value.strip() for value in self.allowed_hosts.split(",") if value.strip()]

    @property
    def retrieval_review_status_list(self) -> list[str]:
        return [value.strip() for value in self.retrieval_review_statuses.split(",") if value.strip()]

    @field_validator("cookie_domain", mode="before")
    @classmethod
    def blank_cookie_domain_is_none(cls, value: str | None) -> str | None:
        return value or None

    @field_validator("cookie_samesite", mode="before")
    @classmethod
    def normalize_samesite(cls, value: str) -> str:
        return value.casefold()

    @model_validator(mode="after")
    def validate_production_security(self) -> Settings:
        if self.translation_provider.casefold() not in {"ollama"}:
            raise ValueError("TRANSLATION_PROVIDER must be ollama")
        if not self.ollama_base_url.startswith(("http://", "https://")):
            raise ValueError("OLLAMA_BASE_URL must be an HTTP URL")
        if not self.ollama_translation_model.strip():
            raise ValueError("OLLAMA_TRANSLATION_MODEL cannot be blank")
        if self.app_env.casefold() not in {"development", "test", "staging", "production"}:
            raise ValueError("APP_ENV must be development, test, staging, or production")
        if self.cookie_samesite not in {"lax", "strict", "none"}:
            raise ValueError("COOKIE_SAMESITE must be lax, strict, or none")
        if self.cookie_samesite == "none" and not self.cookie_secure:
            raise ValueError("COOKIE_SECURE must be true when COOKIE_SAMESITE is none")
        review_statuses = set(self.retrieval_review_status_list)
        if not review_statuses or not review_statuses <= {"pending", "reviewed", "verified"}:
            raise ValueError("RETRIEVAL_REVIEW_STATUSES contains an unsupported value")
        positive_values = {
            "DB_POOL_SIZE": self.db_pool_size,
            "GEMINI_TIMEOUT_SECONDS": self.gemini_timeout_seconds,
            "OLLAMA_TIMEOUT_SECONDS": self.ollama_timeout_seconds,
            "EMBEDDING_DIM": self.embedding_dim,
            "EMBEDDING_BATCH_SIZE": self.embedding_batch_size,
            "TOP_K_VECTOR": self.top_k_vector,
            "TOP_K_LEXICAL": self.top_k_lexical,
            "TOP_K_RERANK": self.top_k_rerank,
            "TOP_K_FINAL": self.top_k_final,
            "MAX_QUERY_VARIANTS": self.max_query_variants,
            "BRIEF_SOURCE_LIMIT": self.brief_source_limit,
            "DETAILED_SOURCE_LIMIT": self.detailed_source_limit,
            "SOURCE_EXCERPT_CHARS": self.source_excerpt_chars,
            "CONVERSATION_HISTORY_MESSAGES": self.conversation_history_messages,
            "MAX_CONTEXT_CHARS": self.max_context_chars,
            "ACCESS_TOKEN_MINUTES": self.access_token_minutes,
            "REFRESH_TOKEN_DAYS": self.refresh_token_days,
            "MAX_REQUEST_BYTES": self.max_request_bytes,
            "RATE_LIMIT_PER_MINUTE": self.rate_limit_per_minute,
            "RATE_LIMIT_AUTH_PER_MINUTE": self.rate_limit_auth_per_minute,
            "RATE_LIMIT_CHAT_PER_MINUTE": self.rate_limit_chat_per_minute,
            "CACHE_TTL_SECONDS": self.cache_ttl_seconds,
            "CACHE_MAX_ENTRIES": self.cache_max_entries,
        }
        if invalid := [name for name, value in positive_values.items() if value <= 0]:
            raise ValueError(f"Settings must be positive: {', '.join(invalid)}")
        if self.db_max_overflow < 0:
            raise ValueError("DB_MAX_OVERFLOW cannot be negative")
        if self.max_query_variants > 8:
            raise ValueError("MAX_QUERY_VARIANTS cannot exceed 8")
        if self.brief_source_limit > self.detailed_source_limit:
            raise ValueError("BRIEF_SOURCE_LIMIT cannot exceed DETAILED_SOURCE_LIMIT")
        if self.detailed_source_limit > self.top_k_rerank:
            raise ValueError("DETAILED_SOURCE_LIMIT cannot exceed TOP_K_RERANK")
        if self.top_k_final > self.top_k_rerank:
            raise ValueError("TOP_K_FINAL cannot exceed TOP_K_RERANK")
        if self.embedding_dim != 1024:
            raise ValueError("This schema requires EMBEDDING_DIM=1024; change it only with a DB migration")
        if not 0 <= self.min_relevance_score <= 1:
            raise ValueError("MIN_RELEVANCE_SCORE must be between 0 and 1")
        if self.app_env.lower() == "production":
            weak_markers = ("replace-with", "change-me", "development")
            secrets_to_check = (self.jwt_secret, self.jwt_refresh_secret, self.api_key_pepper)
            if any(
                len(value) < 32 or any(marker in value.casefold() for marker in weak_markers)
                for value in secrets_to_check
            ):
                raise ValueError("Production secrets must be unique random values of at least 32 characters")
            if len(set(secrets_to_check)) != len(secrets_to_check):
                raise ValueError("JWT and API-key secrets must be different from one another")
            if "*" in self.cors_origin_list:
                raise ValueError("Wildcard CORS is forbidden in production")
            if not self.cors_origin_list:
                raise ValueError("Production CORS origins cannot be empty")
            for origin in self.cors_origin_list:
                parsed = urlsplit(origin)
                if (
                    parsed.scheme != "https"
                    or not parsed.netloc
                    or parsed.username
                    or parsed.password
                    or parsed.path not in {"", "/"}
                    or parsed.query
                    or parsed.fragment
                ):
                    raise ValueError("Production CORS origins must be pathless HTTPS origins")
            if "*" in self.allowed_host_list:
                raise ValueError("Wildcard trusted hosts are forbidden in production")
            if not self.allowed_host_list:
                raise ValueError("ALLOWED_HOSTS cannot be empty in production")
            if any(
                "://" in host or "/" in host or any(char.isspace() for char in host)
                for host in self.allowed_host_list
            ):
                raise ValueError("ALLOWED_HOSTS must contain hostnames, not URLs")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production")
            if not self.database_url.startswith("postgresql+psycopg://"):
                raise ValueError("Production DATABASE_URL must use PostgreSQL with psycopg")
            if any(marker in self.database_url.casefold() for marker in weak_markers):
                raise ValueError("Production DATABASE_URL still contains a placeholder")
            if not self.redis_url.startswith(("redis://", "rediss://")):
                raise ValueError("Production REDIS_URL must use redis:// or rediss://")
            if self.llm_enabled and not self.gemini_api_key:
                raise ValueError("GEMINI_API_KEY is required when LLM_ENABLED is true in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
