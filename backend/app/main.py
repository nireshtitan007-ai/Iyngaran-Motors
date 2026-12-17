from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.core.config import get_settings
from app.core.database import (
    close_mongo_connection,
    connect_to_mongo,
    ensure_phase1_indexes,
    ensure_phase2_and_audit_indexes,
    ensure_phase3_indexes,
    ensure_phase4_indexes,
    ensure_phase5_6_indexes,
)
from app.core.exceptions import register_exception_handlers
from app.core.rate_limit import limiter
from app.core.storage_router import router as storage_router
from app.modules.ai_gateway.router import router as ai_router
from app.modules.analytics.router import router as analytics_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.businesses.router import branches_router, businesses_router
from app.modules.catalogue.router import router as catalogue_router
from app.modules.crm.router import router as crm_router
from app.modules.inspections.router import router as inspections_router
from app.modules.inventory.router import router as inventory_router
from app.modules.inventory_audit.router import router as inventory_audit_router
from app.modules.notifications.router import router as notifications_router
from app.modules.payments.router import router as payments_router
from app.modules.rbac.router import router as rbac_router
from app.modules.sales.router import quotations_router, sales_router
from app.modules.service.router import router as service_router
from app.modules.sync.router import router as sync_router
from app.modules.vehicles.router import router as vehicles_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    if settings.app_env != "test":
        db = await connect_to_mongo()
        await ensure_phase1_indexes(db)
        await ensure_phase2_and_audit_indexes(db)
        await ensure_phase3_indexes(db)
        await ensure_phase4_indexes(db)
        await ensure_phase5_6_indexes(db)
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
    app.include_router(vehicles_router, prefix=prefix)
    app.include_router(inventory_router, prefix=prefix)
    app.include_router(inspections_router, prefix=prefix)
    app.include_router(inventory_audit_router, prefix=prefix)
    app.include_router(crm_router, prefix=prefix)
    app.include_router(quotations_router, prefix=prefix)
    app.include_router(sales_router, prefix=prefix)
    app.include_router(payments_router, prefix=prefix)
    app.include_router(service_router, prefix=prefix)
    app.include_router(analytics_router, prefix=prefix)
    app.include_router(catalogue_router, prefix=prefix)
    app.include_router(notifications_router, prefix=prefix)
    app.include_router(sync_router, prefix=prefix)
    app.include_router(ai_router, prefix=prefix)
    app.include_router(storage_router, prefix=prefix)

    @app.get("/health", tags=["Health"])
    async def health_check() -> dict[str, str]:
        return {"status": "ok", "service": "iyngaran-motors-api"}

    return app


app = create_app()
