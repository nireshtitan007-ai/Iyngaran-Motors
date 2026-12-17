from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status

from app.core.database import get_database
from app.core.dependencies import TenantContext, require_permission
from app.modules.vehicles.schemas import (
    DuplicateCheckOut,
    DuplicateCheckRequest,
    VehicleCreateRequest,
    VehicleMediaOut,
    VehicleOut,
    VehicleUpdateRequest,
)
from app.modules.vehicles.service import VehicleService

router = APIRouter(prefix="/vehicles", tags=["Vehicles & Media"])


@router.get("", response_model=list[VehicleOut])
async def list_vehicles(
    branch_id: str | None = Query(default=None),
    category: str | None = Query(default=None),
    condition_type: str | None = Query(default=None),
    availability_status: str | None = Query(default=None),
    brand: str | None = Query(default=None),
    min_price_paise: int | None = Query(default=None, ge=0),
    max_price_paise: int | None = Query(default=None, ge=0),
    search: str | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("vehicles:read")),
) -> list[dict]:
    service = VehicleService(get_database())
    return await service.list_vehicles(
        ctx,
        branch_id=branch_id,
        category=category,
        condition_type=condition_type,
        availability_status=availability_status,
        brand=brand,
        min_price_paise=min_price_paise,
        max_price_paise=max_price_paise,
        search=search,
    )


@router.post("/check-duplicate", response_model=DuplicateCheckOut)
async def check_duplicate_vehicle(
    payload: DuplicateCheckRequest,
    ctx: TenantContext = Depends(require_permission("vehicles:create")),
) -> dict:
    service = VehicleService(get_database())
    return await service.check_duplicates(ctx, payload)


@router.post("", response_model=VehicleOut, status_code=status.HTTP_201_CREATED)
async def create_vehicle(
    payload: VehicleCreateRequest,
    ctx: TenantContext = Depends(require_permission("vehicles:create")),
) -> dict:
    service = VehicleService(get_database())
    return await service.create_vehicle(ctx, payload)


@router.get("/{vehicle_id}", response_model=VehicleOut)
async def get_vehicle(
    vehicle_id: str,
    ctx: TenantContext = Depends(require_permission("vehicles:read")),
) -> dict:
    service = VehicleService(get_database())
    return await service.get_vehicle(ctx, vehicle_id)


@router.patch("/{vehicle_id}", response_model=VehicleOut)
async def update_vehicle(
    vehicle_id: str,
    payload: VehicleUpdateRequest,
    ctx: TenantContext = Depends(require_permission("vehicles:update")),
) -> dict:
    service = VehicleService(get_database())
    return await service.update_vehicle(ctx, vehicle_id, payload)


@router.post("/{vehicle_id}/images", response_model=VehicleMediaOut, status_code=status.HTTP_201_CREATED)
async def upload_vehicle_image(
    vehicle_id: str,
    file: UploadFile = File(...),
    context: str = Form(default="vehicle_gallery"),
    inspection_id: str | None = Form(default=None),
    inspection_category: str | None = Form(default=None),
    is_primary: bool = Form(default=False),
    ctx: TenantContext = Depends(require_permission("vehicles:media_write")),
) -> dict:
    service = VehicleService(get_database())
    data = await file.read()
    return await service.upload_image(
        ctx,
        vehicle_id,
        filename=file.filename or "image.jpg",
        content_type=file.content_type or "application/octet-stream",
        data=data,
        context=context,
        inspection_id=inspection_id,
        inspection_category=inspection_category,
        is_primary=is_primary,
    )


@router.get("/{vehicle_id}/images", response_model=list[VehicleMediaOut])
async def list_vehicle_images(
    vehicle_id: str,
    ctx: TenantContext = Depends(require_permission("vehicles:read")),
) -> list[dict]:
    service = VehicleService(get_database())
    return await service.list_images(ctx, vehicle_id)


@router.post("/{vehicle_id}/documents", response_model=VehicleMediaOut, status_code=status.HTTP_201_CREATED)
async def upload_vehicle_document(
    vehicle_id: str,
    file: UploadFile = File(...),
    document_type: str = Form(default="rc"),
    title: str = Form(...),
    expiry_date: str | None = Form(default=None),
    ctx: TenantContext = Depends(require_permission("documents:write")),
) -> dict:
    service = VehicleService(get_database())
    data = await file.read()
    return await service.upload_document(
        ctx,
        vehicle_id,
        document_type=document_type,
        title=title,
        content_type=file.content_type or "application/octet-stream",
        data=data,
        expiry_date=expiry_date,
    )


@router.get("/{vehicle_id}/documents", response_model=list[VehicleMediaOut])
async def list_vehicle_documents(
    vehicle_id: str,
    ctx: TenantContext = Depends(require_permission("documents:read")),
) -> list[dict]:
    service = VehicleService(get_database())
    return await service.list_documents(ctx, vehicle_id)
