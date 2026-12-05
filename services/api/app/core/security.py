from __future__ import annotations

import hmac
from collections.abc import Awaitable, Callable

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.config import Settings, resolve_launch_token
from app.core.errors import error_envelope


class LocalSecurityMiddleware(BaseHTTPMiddleware):
    """Enforce Host, Origin, and per-launch X-App-Token validation (D-007)."""

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        super().__init__(app)
        self._settings = settings

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        # 1. Host allow-list validation
        host_header = request.headers.get("host", "")
        host_name = host_header.split(":", 1)[0].strip().lower()
        if host_name and host_name not in self._settings.allowed_hosts_list:
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content=error_envelope("FORBIDDEN_ORIGIN", "Host is not allowed."),
            )

        # 2. Origin allow-list validation (when Origin header is present)
        origin = request.headers.get("origin")
        if origin and origin not in self._settings.cors_origins_list:
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content=error_envelope("FORBIDDEN_ORIGIN", "Origin is not allowed."),
            )

        # Allow CORS preflight requests after Host/Origin check
        if request.method == "OPTIONS":
            return await call_next(request)

        # 3. Require per-launch token on all /api/v1/* endpoints
        if request.url.path.startswith("/api/v1"):
            expected = resolve_launch_token(self._settings)
            provided = request.headers.get("x-app-token", "")
            if not provided or not hmac.compare_digest(provided, expected):
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content=error_envelope(
                        "UNAUTHORIZED",
                        "Missing or invalid X-App-Token header.",
                    ),
                )

        return await call_next(request)
