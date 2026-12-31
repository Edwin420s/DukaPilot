import time
import uuid
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings
from app.core.logging import logger, request_id_ctx


class InMemoryRateLimiter:
    """Sliding-window rate limiter for auth and sensitive endpoints."""

    def __init__(self, max_requests: int = 120, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int | None = None) -> bool:
        now = time.monotonic()
        cap = limit or self.max_requests
        bucket = self._hits[key]
        while bucket and now - bucket[0] > self.window_seconds:
            bucket.popleft()
        if len(bucket) >= cap:
            return False
        bucket.append(now)
        return True

    def reset(self) -> None:
        self._hits.clear()


rate_limiter = InMemoryRateLimiter(max_requests=240, window_seconds=60)


class RequestContextAndSecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        start = time.perf_counter()

        client_ip = request.client.host if request.client else "unknown"
        path = request.url.path

        # Stricter rate limit on auth mutation routes (exempt testclient if needed via higher cap)
        if path.startswith("/api/v1/auth/") and request.method == "POST":
            key = f"auth:{client_ip}:{path}"
            if not rate_limiter.check(key, limit=60):
                request_id_ctx.reset(token)
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Too many requests. Please wait a moment before trying again.",
                        "request_id": req_id,
                    },
                )

        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)

        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "font-src 'self'; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "form-action 'self'"
        )
        if settings.environment.lower() == "production" or settings.cookie_secure:
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        response.headers["X-Response-Time-Ms"] = str(duration_ms)

        if not path.startswith("/health"):
            logger.info(
                "http_request method=%s path=%s status=%s duration_ms=%s",
                request.method,
                path,
                response.status_code,
                duration_ms,
            )

        request_id_ctx.reset(token)
        return response
