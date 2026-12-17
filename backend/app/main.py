from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.core.config import get_settings
from app.core.database import close_mongo_connection, connect_to_mongo, ensure_phase1_indexes
from app.core.exceptions import register_exception_handlers
from app.core.rate_limit import limiter
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.businesses.router import branches_router, businesses_router
from app.modules.rbac.router import router as rbac_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    if settings.app_env != "test":
        db = await connect_to_mongo()
        await ensure_phase1_indexes(db)
    yield
    if settings.app_env != "test":
        await close_mongo_connection()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Two-Wheeler Business Management SaaS Platform API",
        lifespan=lifespan,
    )

    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore[arg-type]
    register_exception_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Business-Id", "Idempotency-Key"],
    )

    prefix = settings.api_v1_prefix
    app.include_router(auth_router, prefix=prefix)
    app.include_router(businesses_router, prefix=prefix)
    app.include_router(branches_router, prefix=prefix)
    app.include_router(rbac_router, prefix=prefix)
    app.include_router(audit_router, prefix=prefix)

    @app.get("/health", tags=["Health"])
    async def health_check() -> dict[str, str]:
        return {"status": "ok", "service": "iyngaran-motors-api"}

    return app


app = create_app()
