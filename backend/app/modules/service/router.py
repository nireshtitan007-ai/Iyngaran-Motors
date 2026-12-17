from fastapi import APIRouter, Depends, Query, status

from app.core.database import get_database
from app.core.dependencies import TenantContext, require_permission
from app.modules.service.schemas import (
    ServiceRecordCreateRequest,
    ServiceRecordOut,
    ServiceRecordUpdateRequest,
    ServiceReminderOut,
)
from app.modules.service.service import ServiceManagementService

router = APIRouter(prefix="/service", tags=["Service Management"])


@router.post("/records", response_model=ServiceRecordOut, status_code=status.HTTP_201_CREATED)
async def create_service_record(
    payload: ServiceRecordCreateRequest,
    ctx: TenantContext = Depends(require_permission("service:write")),
) -> dict:
    return await ServiceManagementService(get_database()).create_record(ctx, payload)


@router.get("/records", response_model=list[ServiceRecordOut])
async def list_service_records(
    status_filter: str | None = Query(default=None, alias="status"),
    ctx: TenantContext = Depends(require_permission("service:read")),
) -> list[dict]:
    return await ServiceManagementService(get_database()).list_records(
        ctx, status_filter=status_filter
    )


@router.patch("/records/{record_id}", response_model=ServiceRecordOut)
async def update_service_record(
    record_id: str,
    payload: ServiceRecordUpdateRequest,
    ctx: TenantContext = Depends(require_permission("service:write")),
) -> dict:
    return await ServiceManagementService(get_database()).update_record(ctx, record_id, payload)


@router.get("/reminders", response_model=list[ServiceReminderOut])
async def list_service_reminders(
    days_ahead: int = Query(default=30, ge=1, le=365),
    ctx: TenantContext = Depends(require_permission("service:read")),
) -> list[dict]:
    return await ServiceManagementService(get_database()).list_reminders(
        ctx, days_ahead=days_ahead
    )
