from fastapi import APIRouter, Depends, Query

from app.core.database import get_database
from app.core.dependencies import TenantContext, get_tenant_context
from app.core.exceptions import PermissionDeniedError
from app.modules.analytics.schemas import AnalyticsDashboardOut
from app.modules.analytics.service import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["Analytics"])


def require_analytics_access(ctx: TenantContext = Depends(get_tenant_context)) -> TenantContext:
    allowed = {"analytics:read_financial", "analytics:read_sales", "analytics:read_stock"}
    if not (allowed & ctx.permissions):
        raise PermissionDeniedError("Missing analytics permission")
    return ctx


@router.get("/dashboard", response_model=AnalyticsDashboardOut)
async def get_analytics_dashboard(
    branch_id: str | None = Query(default=None),
    category: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    ctx: TenantContext = Depends(require_analytics_access),
) -> dict:
    return await AnalyticsService(get_database()).get_dashboard(
        ctx,
        branch_id=branch_id,
        category=category,
        date_from=date_from,
        date_to=date_to,
    )
