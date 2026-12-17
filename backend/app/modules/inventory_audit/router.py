from typing import Literal

from fastapi import APIRouter, Depends, File, Header, Query, Response, UploadFile, status

from app.core.database import get_database
from app.core.dependencies import TenantContext, require_permission
from app.modules.inventory_audit.schemas import (
    ApprovalRequestOut,
    ApprovalReviewRequest,
    AuditActivityLogOut,
    AuditDashboardOut,
    AuditRecordOut,
    AuditRecordUpsertRequest,
    AuditSessionCreateRequest,
    AuditSessionOut,
    ImportBatchOut,
    ImportConfirmRequest,
)
from app.modules.inventory_audit.service import InventoryAuditService

router = APIRouter(prefix="/inventory-audit", tags=["Vehicle Audit & Bulk Import"])


@router.get("/dashboard", response_model=AuditDashboardOut)
async def get_audit_dashboard(
    ctx: TenantContext = Depends(require_permission("vehicles:read")),
) -> dict:
    service = InventoryAuditService(get_database())
    return await service.get_dashboard(ctx)


@router.get("/activity-logs", response_model=list[AuditActivityLogOut])
async def list_audit_activity_logs(
    vehicle_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    ctx: TenantContext = Depends(require_permission("audit:read")),
) -> list[dict]:
    service = InventoryAuditService(get_database())
    return await service.list_activity_logs(ctx, vehicle_id=vehicle_id, limit=limit)


@router.post("/sessions", response_model=AuditSessionOut, status_code=status.HTTP_201_CREATED)
async def create_audit_session(
    payload: AuditSessionCreateRequest,
    ctx: TenantContext = Depends(require_permission("audit:import")),
) -> dict:
    service = InventoryAuditService(get_database())
    return await service.create_session(ctx, payload)


@router.get("/sessions", response_model=list[AuditSessionOut])
async def list_audit_sessions(
    ctx: TenantContext = Depends(require_permission("audit:read")),
) -> list[dict]:
    service = InventoryAuditService(get_database())
    return await service.list_sessions(ctx)


@router.post("/sessions/{session_id}/records", response_model=AuditRecordOut, status_code=status.HTTP_201_CREATED)
async def record_vehicle_audit(
    session_id: str,
    payload: AuditRecordUpsertRequest,
    ctx: TenantContext = Depends(require_permission("audit:import")),
) -> dict:
    service = InventoryAuditService(get_database())
    return await service.record_vehicle_audit(ctx, session_id, payload)


@router.post("/sessions/{session_id}/complete", response_model=AuditSessionOut)
async def complete_audit_session(
    session_id: str,
    ctx: TenantContext = Depends(require_permission("audit:import")),
) -> dict:
    service = InventoryAuditService(get_database())
    return await service.complete_session(ctx, session_id)


@router.get("/export")
async def export_inventory(
    file_format: Literal["xlsx", "csv"] = Query(default="xlsx"),
    ctx: TenantContext = Depends(require_permission("audit:export")),
) -> Response:
    service = InventoryAuditService(get_database())
    content = await service.export_inventory(ctx, file_format)
    media = (
        "text/csv"
        if file_format == "csv"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return Response(
        content=content,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="iyngaran-inventory.{file_format}"'},
    )


@router.get("/template")
async def download_import_template(
    file_format: Literal["xlsx", "csv"] = Query(default="xlsx"),
    _: TenantContext = Depends(require_permission("audit:import")),
) -> Response:
    content = InventoryAuditService.get_template(file_format)
    media = (
        "text/csv"
        if file_format == "csv"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return Response(
        content=content,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="iyngaran-audit-template.{file_format}"'},
    )


@router.post("/imports/preview", response_model=ImportBatchOut, status_code=status.HTTP_201_CREATED)
async def preview_bulk_import(
    file: UploadFile = File(...),
    ctx: TenantContext = Depends(require_permission("audit:import")),
) -> dict:
    service = InventoryAuditService(get_database())
    data = await file.read()
    return await service.preview_import(ctx, filename=file.filename or "upload.csv", data=data)


@router.get("/imports/{batch_id}", response_model=ImportBatchOut)
async def get_import_batch(
    batch_id: str,
    ctx: TenantContext = Depends(require_permission("audit:import")),
) -> dict:
    service = InventoryAuditService(get_database())
    return await service.get_import_batch(ctx, batch_id)


@router.get("/imports/{batch_id}/errors")
async def download_import_errors(
    batch_id: str,
    file_format: Literal["csv", "xlsx"] = Query(default="csv"),
    ctx: TenantContext = Depends(require_permission("audit:import")),
) -> Response:
    service = InventoryAuditService(get_database())
    content = await service.download_error_report(ctx, batch_id, file_format=file_format)
    media = (
        "text/csv"
        if file_format == "csv"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return Response(
        content=content,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="import-errors-{batch_id}.{file_format}"'},
    )


@router.post("/imports/{batch_id}/confirm", response_model=ImportBatchOut)
async def confirm_bulk_import(
    batch_id: str,
    payload: ImportConfirmRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: TenantContext = Depends(require_permission("audit:import")),
) -> dict:
    service = InventoryAuditService(get_database())
    return await service.confirm_import(
        ctx, batch_id, payload, idempotency_key=idempotency_key
    )


@router.get("/approvals", response_model=list[ApprovalRequestOut])
async def list_approval_requests(
    status_filter: str | None = Query(default=None, alias="status"),
    ctx: TenantContext = Depends(require_permission("audit:approve")),
) -> list[dict]:
    service = InventoryAuditService(get_database())
    return await service.list_approvals(ctx, status_filter=status_filter)


@router.post("/approvals/{request_id}/review", response_model=ApprovalRequestOut)
async def review_approval_request(
    request_id: str,
    payload: ApprovalReviewRequest,
    ctx: TenantContext = Depends(require_permission("audit:approve")),
) -> dict:
    service = InventoryAuditService(get_database())
    return await service.review_approval(ctx, request_id, payload)
