"""Request limits, security headers and an access audit line.

The rate limit is held in memory, so it applies per server process. Behind a proxy, run
uvicorn with --proxy-headers so the real client address is seen.
"""
import logging
import time
from collections import deque

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core.config import get_settings

audit = logging.getLogger("voice_receptionist.audit")
AUTH_PATHS = ("/auth/login", "/auth/register", "/auth/refresh")
_hits: dict[tuple, deque] = {}


def _allowed(key: tuple, limit: int) -> bool:
    now = time.monotonic()
    if len(_hits) > 10_000:
        _hits.clear()  # crude cap on memory use
    window = _hits.setdefault(key, deque())
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= limit:
        return False
    window.append(now)
    return True


def install_security(app: FastAPI) -> None:
    @app.middleware("http")
    async def protect(request: Request, call_next):
        s = get_settings()
        path = request.url.path
        ip = request.client.host if request.client else "unknown"
        length = request.headers.get("content-length", "0")
        if not length.isdigit() or int(length) > s.max_request_mb * 1024 * 1024:
            return JSONResponse({"detail": "Request is too large"}, 413)
        if s.rate_limit_enabled:
            is_auth = path in AUTH_PATHS
            limit = s.auth_rate_limit_per_minute if is_auth else s.rate_limit_per_minute
            if not _allowed((ip, path if is_auth else "all"), limit):
                return JSONResponse({"detail": "Too many requests"}, 429, {"Retry-After": "60"})
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            # The telephony callback path contains a secret, so it is never logged.
            shown = "/telephony/[redacted]" if path.startswith("/telephony/exotel") else path
            audit.info("%s %s %s from %s", request.method, shown, response.status_code, ip)
        return response
