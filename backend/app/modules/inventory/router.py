from fastapi import APIRouter, Depends, Query

from app.core.database import get_database
from app.core.dependencies import TenantContext, require_permission
from app.modules.inventory.schemas import (
    InventoryAgeingBucket,
    InventoryHistoryOut,
    InventoryReserveRequest,
    InventoryTransitionRequest,
)
from app.modules.inventory.service import InventoryService
from app.modules.vehicles.schemas import VehicleOut

router = APIRouter(prefix="/inventory", tags=["Inventory"])


@router.get("/ageing", response_model=list[InventoryAgeingBucket])
async def get_inventory_ageing(
    branch_id: str | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("inventory:read")),
) -> list[dict]:
    service = InventoryService(get_database())
    return await service.get_ageing(ctx, branch_id=branch_id)


@router.post("/{vehicle_id}/transition", response_model=VehicleOut)
async def transition_vehicle_status(
    vehicle_id: str,
    payload: InventoryTransitionRequest,
    ctx: TenantContext = Depends(require_permission("inventory:transition")),
) -> dict:
    service = InventoryService(get_database())
    return await service.transition_status(ctx, vehicle_id, payload)


@router.post("/{vehicle_id}/reserve", response_model=VehicleOut)
async def reserve_vehicle(
    vehicle_id: str,
    payload: InventoryReserveRequest,
    ctx: TenantContext = Depends(require_permission("inventory:reserve")),
) -> dict:
    service = InventoryService(get_database())
    return await service.reserve_vehicle(ctx, vehicle_id, payload)


@router.post("/{vehicle_id}/release", response_model=VehicleOut)
async def release_vehicle_reservation(
    vehicle_id: str,
    reason: str = Query(default="Reservation released"),
    ctx: TenantContext = Depends(require_permission("inventory:reserve")),
) -> dict:
    service = InventoryService(get_database())
    return await service.release_reservation(ctx, vehicle_id, reason=reason)


@router.get("/{vehicle_id}/history", response_model=list[InventoryHistoryOut])
async def get_vehicle_inventory_history(
    vehicle_id: str,
    ctx: TenantContext = Depends(require_permission("vehicles:read")),
) -> list[dict]:
    service = InventoryService(get_database())
    return await service.get_history(ctx, vehicle_id)
