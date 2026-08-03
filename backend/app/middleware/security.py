from __future__ import annotations

import hashlib
import hmac
import time
import uuid

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import get_settings
from app.services.rate_limit import rate_limiter

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_EXEMPT = {"/auth/login", "/auth/register", "/auth/csrf"}
RATE_EXEMPT_PREFIXES = ("/health", "/docs", "/openapi.json", "/metrics")


class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        settings = get_settings()
        request_id = request.headers.get("x-request-id", "")
        try:
            uuid.UUID(request_id)
        except (ValueError, TypeError):
            request_id = str(uuid.uuid4())
        request.state.request_id = request_id

        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > settings.max_request_bytes:
            return self._error(413, "حجم درخواست بیش از حد مجاز است.", request_id)

        if request.method not in SAFE_METHODS and request.url.path not in CSRF_EXEMPT:
            has_cookie_auth = bool(
                request.cookies.get(settings.access_cookie_name)
                or request.cookies.get(settings.refresh_cookie_name)
            )
            has_bearer = request.headers.get("authorization", "").lower().startswith("bearer ")
            has_api_key = bool(request.headers.get("x-api-key"))
            if has_cookie_auth and not has_bearer and not has_api_key:
                expected = request.cookies.get(settings.csrf_cookie_name, "")
                supplied = request.headers.get("x-csrf-token", "")
                if not expected or not hmac.compare_digest(expected, supplied):
                    return self._error(403, "اعتبارسنجی امنیتی درخواست ناموفق بود.", request_id)

        if not request.url.path.startswith(RATE_EXEMPT_PREFIXES):
            limit = settings.rate_limit_per_minute
            if request.url.path in {"/auth/login", "/auth/register", "/auth/refresh"}:
                limit = settings.rate_limit_auth_per_minute
            elif request.url.path in {"/chat", "/v1/chat", "/api/v1/chat"}:
                limit = settings.rate_limit_chat_per_minute
            host = request.client.host if request.client else "unknown"
            identity = hashlib.sha256(f"{settings.api_key_pepper}:{host}".encode()).hexdigest()[:24]
            result = rate_limiter.check(f"{identity}:{request.url.path}", limit)
            if not result.allowed:
                response = self._error(429, "تعداد درخواست‌ها بیش از حد مجاز است.", request_id)
                response.headers["Retry-After"] = str(result.retry_after)
                response.headers["X-RateLimit-Remaining"] = "0"
                return response

        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["X-Response-Time"] = f"{(time.perf_counter() - started) * 1000:.1f}ms"
        if settings.cookie_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @staticmethod
    def _error(status: int, detail: str, request_id: str) -> JSONResponse:
        return JSONResponse(
            status_code=status,
            content={"error": {"code": status, "message": detail, "request_id": request_id}},
        )
