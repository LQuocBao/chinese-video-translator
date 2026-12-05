from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings, resolve_launch_token
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.security import LocalSecurityMiddleware


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        # Generate/resolve the per-launch token on startup (never loads AI models).
        resolve_launch_token(cfg)
        yield

    app = FastAPI(
        title="Chinese Video Translator API",
        version="0.1.0",
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
        redoc_url=None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-App-Token", "Idempotency-Key", "If-Match"],
    )
    app.add_middleware(LocalSecurityMiddleware, settings=cfg)

    register_exception_handlers(app)
    app.include_router(api_v1_router)
    return app


app = create_app()
