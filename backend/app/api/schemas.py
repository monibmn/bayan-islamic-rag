from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

Language = Literal["fa", "ar", "ku", "en"]
Confidence = Literal["high", "medium", "low", "none"]


class ApiModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class ChatRequest(ApiModel):
    message: str = Field(min_length=2, max_length=4000, description="User question")
    conversation_id: int | None = Field(default=None, ge=1)
    language: Language | None = None
    use_cache: bool = True
    answer_mode: Literal["concise", "balanced", "detailed"] = "balanced"
    source_ids: list[int] | None = Field(default=None, max_length=20)
    source_categories: list[str] | None = Field(default=None, max_length=8)

    @field_validator("message")
    @classmethod
    def clean_message(cls, value: str) -> str:
        value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", value).strip()
        if len(value) < 2:
            raise ValueError("Question is too short")
        return value


class Citation(ApiModel):
    index: int = Field(ge=1)
    chunk_id: int
    source_id: int | None = None
    book: str
    author: str | None = None
    volume: str | None = None
    page: str | None = None
    chapter: str | None = None
    verse_key: str | None = None
    hadith_number: str | None = None
    excerpt: str
    relevance_score: float = Field(ge=0, le=1)
    authority_rank: int = Field(default=50, ge=0, le=100)
    verified: bool = True


class RetrievalMeta(ApiModel):
    strategy: str = "hybrid-rrf-rerank"
    candidates: int = 0
    evidence_count: int = 0
    model: str | None = None
    latency_ms: int = 0


class ChatResponse(ApiModel):
    answer: str
    confidence: Confidence
    confidence_score: float = Field(ge=0, le=1)
    sources: list[Citation]
    limitations: list[str] = Field(default_factory=list)
    conversation_id: int | None = None
    message_id: int | None = None
    language: Language = "fa"
    cached: bool = False
    tts_text: str | None = None
    request_id: str | None = None
    retrieval: RetrievalMeta = Field(default_factory=RetrievalMeta)


class HealthResponse(ApiModel):
    status: Literal["ok", "degraded"]
    database: str
    cache: str
    version: str
    phase: str = "phase-7-production"


class RegisterRequest(ApiModel):
    username: str = Field(min_length=3, max_length=40)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    preferred_language: Language = "fa"

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        if any(char.isspace() or ord(char) < 32 for char in value):
            raise ValueError("Username cannot contain whitespace or control characters")
        return value

    @field_validator("password")
    @classmethod
    def reject_common_passwords(cls, value: str) -> str:
        lowered = value.casefold()
        if lowered in {"password1234", "123456789012", "qwerty123456", "adminadmin123"}:
            raise ValueError("Choose a less common password")
        return value


class LoginRequest(ApiModel):
    username_or_email: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class UserPreferences(ApiModel):
    preferred_language: Language


class UserOut(ApiModel):
    id: int
    username: str
    email: str
    role: Literal["admin", "user"]
    preferred_language: Language
    subscription_status: str
    is_active: bool
    created_at: datetime | None = None


class AuthResponse(ApiModel):
    expires_in: int
    csrf_token: str
    user: UserOut


class CsrfResponse(ApiModel):
    csrf_token: str


class AuthSessionOut(ApiModel):
    id: int
    user_agent: str | None = None
    expires_at: datetime
    last_used_at: datetime | None = None
    created_at: datetime
    current: bool = False


class ConversationSummary(ApiModel):
    id: int
    title: str | None
    language: Language
    created_at: datetime | None = None
    updated_at: datetime | None = None


class MessageOut(ApiModel):
    id: int
    sender: Literal["user", "assistant", "system"]
    content: str
    language: Language
    confidence: Confidence | None = None
    confidence_score: float | None = None
    metadata: dict[str, Any] | None = None
    created_at: datetime | None = None


class ConversationDetail(ConversationSummary):
    messages: list[MessageOut]


class SourceOut(ApiModel):
    id: int
    title: str
    author: str | None = None
    school: str | None = None
    category: str
    language: Language
    license: str | None = None
    status: Literal["active", "inactive", "quarantined"] = "active"
    edition: str | None = None
    publisher: str | None = None
    publication_year: str | None = None
    review_status: Literal["pending", "reviewed", "verified"] = "pending"
    authority_rank: int = Field(default=50, ge=0, le=100)
    created_at: datetime | None = None


class SourceCreate(ApiModel):
    title: str = Field(min_length=1, max_length=500)
    author: str | None = Field(default=None, max_length=300)
    school: str | None = Field(default=None, max_length=100)
    category: Literal["quran", "hadith", "tafsir", "fiqh"]
    language: Language = "ar"
    license: str | None = Field(default=None, max_length=300)
    storage_uri: str | None = Field(default=None, max_length=1000)
    edition: str | None = Field(default=None, max_length=300)
    publisher: str | None = Field(default=None, max_length=300)
    publication_year: str | None = Field(default=None, max_length=20)
    review_status: Literal["pending", "reviewed", "verified"] = "pending"
    authority_rank: int = Field(default=50, ge=0, le=100)
    initial_text: str | None = Field(default=None, max_length=20_000)
    topic: str | None = Field(default=None, max_length=300)


class SourceUpdate(ApiModel):
    title: str | None = Field(default=None, max_length=500)
    author: str | None = Field(default=None, max_length=300)
    school: str | None = Field(default=None, max_length=100)
    category: Literal["quran", "hadith", "tafsir", "fiqh"] | None = None
    language: Language | None = None
    license: str | None = Field(default=None, max_length=300)
    status: Literal["active", "inactive", "quarantined"] | None = None
    storage_uri: str | None = Field(default=None, max_length=1000)
    edition: str | None = Field(default=None, max_length=300)
    publisher: str | None = Field(default=None, max_length=300)
    publication_year: str | None = Field(default=None, max_length=20)
    review_status: Literal["pending", "reviewed", "verified"] | None = None
    authority_rank: int | None = Field(default=None, ge=0, le=100)

    @model_validator(mode="after")
    def reject_null_for_required_database_fields(self):
        required = {"title", "category", "language", "status", "review_status", "authority_rank"}
        null_fields = [field for field in required & self.model_fields_set if getattr(self, field) is None]
        if null_fields:
            raise ValueError(f"Fields cannot be null: {', '.join(sorted(null_fields))}")
        return self


class SearchResult(ApiModel):
    chunk_id: int
    source_id: int
    title: str
    author: str | None = None
    category: str
    language: Language
    page_number: str | None = None
    volume: str | None = None
    chapter: str | None = None
    topic: str | None = None
    snippet: str


class ApiKeyCreate(ApiModel):
    name: str = Field(min_length=1, max_length=120)


class ApiKeyOut(ApiModel):
    id: int
    name: str
    key_prefix: str
    is_active: bool
    created_at: datetime | None = None
    last_used_at: datetime | None = None


class ApiKeyCreated(ApiKeyOut):
    api_key: str


class FeedbackRequest(ApiModel):
    message_id: int | None = Field(default=None, ge=1)
    rating: int = Field(ge=1, le=5)
    note: str | None = Field(default=None, max_length=2000)


class MetricsResponse(ApiModel):
    users: int
    sources: int
    chunks: int
    messages: int
    requests: int
    avg_latency_ms: int
    languages: dict[str, int]
    confidence: dict[str, int]
    cache: dict[str, Any]


class SummarizeRequest(ApiModel):
    text: str = Field(min_length=1, max_length=12_000)
    language: Language | None = None
    max_sentences: int = Field(default=4, ge=1, le=10)


class SummarizeResponse(ApiModel):
    summary: str
    language: Language


class TranslateRequest(ApiModel):
    text: str = Field(min_length=1, max_length=20_000)
    target_language: Language
    source_language: Language | None = None


class TranslateResponse(ApiModel):
    translated_text: str
    target_language: Language
    source_language: Language | None = None
    model: str


class TTSRequest(ApiModel):
    text: str = Field(min_length=1, max_length=4000)
    language: Language | None = None


class TTSResponse(ApiModel):
    text: str
    language: Language
    provider: str = "browser-speech-synthesis"
    audio_url: str | None = None
