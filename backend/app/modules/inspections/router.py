from fastapi import APIRouter, Depends, Query, Response, status

from app.core.database import get_database
from app.core.dependencies import TenantContext, require_permission
from app.modules.inspections.schemas import (
    InspectionCreateRequest,
    InspectionOut,
    InspectionReviewRequest,
    InspectionTemplateCreateRequest,
    InspectionTemplateOut,
    InspectionTemplateUpdateRequest,
    InspectionUpdateRequest,
)
from app.modules.inspections.service import InspectionService

router = APIRouter(prefix="/inspections", tags=["Inspections & Templates"])


@router.get("/templates", response_model=list[InspectionTemplateOut])
async def list_inspection_templates(
    ctx: TenantContext = Depends(require_permission("inspections:read")),
) -> list[dict]:
    service = InspectionService(get_database())
    return await service.list_templates(ctx)


@router.post("/templates", response_model=InspectionTemplateOut, status_code=status.HTTP_201_CREATED)
async def create_inspection_template(
    payload: InspectionTemplateCreateRequest,
    ctx: TenantContext = Depends(require_permission("inspections:templates_manage")),
) -> dict:
    service = InspectionService(get_database())
    return await service.create_template(ctx, payload)


@router.patch("/templates/{template_id}", response_model=InspectionTemplateOut)
async def update_inspection_template(
    template_id: str,
    payload: InspectionTemplateUpdateRequest,
    ctx: TenantContext = Depends(require_permission("inspections:templates_manage")),
) -> dict:
    service = InspectionService(get_database())
    return await service.update_template(ctx, template_id, payload)


@router.post("", response_model=InspectionOut, status_code=status.HTTP_201_CREATED)
async def create_inspection(
    payload: InspectionCreateRequest,
    ctx: TenantContext = Depends(require_permission("inspections:assign")),
) -> dict:
    service = InspectionService(get_database())
    return await service.create_inspection(ctx, payload)


@router.get("", response_model=list[InspectionOut])
async def list_inspections(
    vehicle_id: str | None = Query(default=None),
    approval_status: str | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("inspections:read")),
) -> list[dict]:
    service = InspectionService(get_database())
    return await service.list_inspections(
        ctx, vehicle_id=vehicle_id, approval_status=approval_status
    )


@router.get("/{inspection_id}", response_model=InspectionOut)
async def get_inspection(
    inspection_id: str,
    ctx: TenantContext = Depends(require_permission("inspections:read")),
) -> dict:
    service = InspectionService(get_database())
    return await service.get_inspection(ctx, inspection_id)


@router.patch("/{inspection_id}", response_model=InspectionOut)
async def update_inspection(
    inspection_id: str,
    payload: InspectionUpdateRequest,
    ctx: TenantContext = Depends(require_permission("inspections:execute")),
) -> dict:
    service = InspectionService(get_database())
    return await service.update_inspection(ctx, inspection_id, payload)


@router.post("/{inspection_id}/submit", response_model=InspectionOut)
async def submit_inspection(
    inspection_id: str,
    ctx: TenantContext = Depends(require_permission("inspections:execute")),
) -> dict:
    service = InspectionService(get_database())
    return await service.submit_inspection(ctx, inspection_id)


@router.post("/{inspection_id}/review", response_model=InspectionOut)
async def review_inspection(
    inspection_id: str,
    payload: InspectionReviewRequest,
    ctx: TenantContext = Depends(require_permission("inspections:approve")),
) -> dict:
    service = InspectionService(get_database())
    return await service.review_inspection(ctx, inspection_id, payload)


@router.get("/{inspection_id}/report.pdf")
async def download_inspection_pdf(
    inspection_id: str,
    ctx: TenantContext = Depends(require_permission("inspections:read")),
) -> Response:
    service = InspectionService(get_database())
    pdf_bytes = await service.generate_report_pdf(ctx, inspection_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="inspection-{inspection_id}.pdf"'},
    )
