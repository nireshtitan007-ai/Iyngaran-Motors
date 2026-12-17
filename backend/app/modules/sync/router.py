from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core.database import get_database
from app.core.dependencies import TenantContext, get_tenant_context
from app.modules.crm.schemas import CustomerCreateRequest
from app.modules.crm.service import CRMService
from app.modules.vehicles.schemas import VehicleCreateRequest, VehicleUpdateRequest
from app.modules.vehicles.service import VehicleService
from app.shared.bson_types import serialize_doc, to_object_id
from app.shared.idempotency import check_idempotency, save_idempotency

router = APIRouter(prefix="/sync", tags=["Mobile Offline Sync"])


class SyncMutationItem(BaseModel):
    mutation_id: str = Field(min_length=4, max_length=120)
    operation: Literal["vehicle.create", "vehicle.update", "customer.create"]
    entity_id: str | None = None
    base_version: int | None = None
    payload: dict[str, Any]


class SyncBatchRequest(BaseModel):
    mutations: list[SyncMutationItem] = Field(min_length=1, max_length=50)


class SyncMutationResult(BaseModel):
    mutation_id: str
    status: Literal["applied", "conflict", "error"]
    entity_id: str | None = None
    server_version: int | None = None
    server_snapshot: dict[str, Any] | None = None
    message: str | None = None


@router.post("/batch", response_model=list[SyncMutationResult])
async def process_sync_batch(
    body: SyncBatchRequest,
    ctx: TenantContext = Depends(get_tenant_context),
) -> list[dict[str, Any]]:
    db = get_database()
    veh_service = VehicleService(db)
    crm_service = CRMService(db)
    results: list[dict[str, Any]] = []

    for item in body.mutations:
        cached = await check_idempotency(
            db,
            business_id=ctx.business_id,
            endpoint=f"sync:{item.operation}",
            key=item.mutation_id,
            payload=item.payload,
        )
        if cached:
            results.append(cached)
            continue

        try:
            if item.operation == "vehicle.create":
                if "vehicles:create" not in ctx.permissions:
                    raise PermissionError("Missing vehicles:create permission")
                created = await veh_service.create_vehicle(
                    ctx, VehicleCreateRequest(**item.payload)
                )
                res = {
                    "mutation_id": item.mutation_id,
                    "status": "applied",
                    "entity_id": created["id"],
                    "server_version": created["version"],
                    "server_snapshot": None,
                    "message": "Created",
                }
            elif item.operation == "vehicle.update":
                if "vehicles:update" not in ctx.permissions:
                    raise PermissionError("Missing vehicles:update permission")
                if not item.entity_id:
                    raise ValueError("entity_id required for vehicle.update")

                existing = await db["vehicles"].find_one(
                    {"_id": to_object_id(item.entity_id), "business_id": to_object_id(ctx.business_id)}
                )
                if not existing:
                    raise ValueError("Vehicle not found")

                if item.base_version is not None and existing["version"] != item.base_version:
                    # Never silently overwrite newer server-side records!
                    res = {
                        "mutation_id": item.mutation_id,
                        "status": "conflict",
                        "entity_id": item.entity_id,
                        "server_version": existing["version"],
                        "server_snapshot": serialize_doc(existing),
                        "message": "Server record is newer than offline base_version",
                    }
                    results.append(res)
                    continue

                upd_req = VehicleUpdateRequest(**item.payload, expected_version=item.base_version)
                updated = await veh_service.update_vehicle(ctx, item.entity_id, upd_req)
                res = {
                    "mutation_id": item.mutation_id,
                    "status": "applied",
                    "entity_id": updated["id"],
                    "server_version": updated["version"],
                    "server_snapshot": None,
                    "message": "Updated",
                }
            elif item.operation == "customer.create":
                if "crm:write" not in ctx.permissions:
                    raise PermissionError("Missing crm:write permission")
                created_c = await crm_service.create_customer(
                    ctx, CustomerCreateRequest(**item.payload)
                )
                res = {
                    "mutation_id": item.mutation_id,
                    "status": "applied",
                    "entity_id": created_c["id"],
                    "server_version": 1,
                    "server_snapshot": None,
                    "message": "Created",
                }
            else:
                res = {
                    "mutation_id": item.mutation_id,
                    "status": "error",
                    "message": "Unsupported operation",
                }

            await save_idempotency(
                db,
                business_id=ctx.business_id,
                user_id=ctx.user_id,
                endpoint=f"sync:{item.operation}",
                key=item.mutation_id,
                payload=item.payload,
                status_code=200,
                response_body=res,
            )
            results.append(res)
        except Exception as exc:
            results.append(
                {
                    "mutation_id": item.mutation_id,
                    "status": "error",
                    "entity_id": item.entity_id,
                    "message": str(exc),
                }
            )

    return results
