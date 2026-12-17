from datetime import timedelta, timezone
from typing import Any

from app.core.dependencies import TenantContext
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.modules.audit.service import AuditService
from app.modules.inventory.schemas import InventoryReserveRequest, InventoryTransitionRequest
from app.modules.vehicles.repository import VehicleRepository
from app.modules.vehicles.service import VehicleService
from app.shared.bson_types import serialize_doc, to_object_id, utc_now

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"pending_inspection", "under_preparation", "available", "archived"},
    "pending_inspection": {"under_preparation", "available", "archived"},
    "under_preparation": {"available", "pending_inspection", "archived"},
    "available": {"reserved", "sold", "under_preparation", "archived"},
    "reserved": {"available", "sold", "archived"},
    "sold": {"delivered", "returned"},
    "delivered": {"returned"},
    "returned": {"pending_inspection", "under_preparation", "available", "archived"},
    "archived": {"draft", "pending_inspection", "under_preparation"},
}


class InventoryService:
    def __init__(self, db: Any) -> None:
        self.db = db
        self.vehicle_repo = VehicleRepository(db)
        self.audit = AuditService(db)

    async def transition_status(
        self,
        ctx: TenantContext,
        vehicle_id: str,
        payload: InventoryTransitionRequest,
        *,
        reference_type: str = "manual",
        reference_id: str | None = None,
    ) -> dict[str, Any]:
        vehicle = await self.vehicle_repo.find_by_id(
            ctx.business_id, vehicle_id, allowed_branch_ids=ctx.allowed_branch_ids or None
        )
        if not vehicle:
            raise NotFoundError("Vehicle not found")

        current_status = vehicle["availability_status"]
        if payload.to_status == current_status:
            raise AppError(f"Vehicle is already in '{current_status}' status")

        allowed = ALLOWED_TRANSITIONS.get(current_status, set())
        if payload.to_status not in allowed:
            raise AppError(
                f"Invalid inventory transition from '{current_status}' to '{payload.to_status}'",
                code="invalid_transition",
            )

        if payload.expected_version is not None and vehicle["version"] != payload.expected_version:
            raise ConflictError("Vehicle version conflict", code="version_conflict")

        now = utc_now()
        set_fields: dict[str, Any] = {
            "availability_status": payload.to_status,
            "updated_by": to_object_id(ctx.user_id),
            "updated_at": now,
            "version": vehicle["version"] + 1,
        }
        if payload.to_status == "available" and not vehicle.get("available_since"):
            set_fields["available_since"] = now
        if payload.to_status != "reserved":
            set_fields["active_reservation"] = None

        updated = await self.db["vehicles"].find_one_and_update(
            {
                "_id": to_object_id(vehicle_id),
                "business_id": to_object_id(ctx.business_id),
                "availability_status": current_status,
                "version": vehicle["version"],
            },
            {"$set": set_fields},
            return_document=True,
        )
        if not updated:
            raise ConflictError(
                "Vehicle status changed concurrently; please refresh and retry",
                code="concurrent_status_change",
            )

        await self.db["inventory_history"].insert_one(
            {
                "business_id": to_object_id(ctx.business_id),
                "branch_id": vehicle["branch_id"],
                "vehicle_id": vehicle["_id"],
                "from_status": current_status,
                "to_status": payload.to_status,
                "reason": payload.reason,
                "reference_type": reference_type,
                "reference_id": reference_id,
                "actor_user_id": to_object_id(ctx.user_id),
                "created_at": now,
            }
        )
        await self.db["audit_activity_logs"].insert_one(
            {
                "business_id": to_object_id(ctx.business_id),
                "branch_id": vehicle["branch_id"],
                "vehicle_id": vehicle["_id"],
                "actor_user_id": to_object_id(ctx.user_id),
                "actor_name": ctx.full_name,
                "action_type": "inventory_status_change",
                "previous_values": {"availability_status": current_status},
                "updated_values": {"availability_status": payload.to_status},
                "import_batch_id": None,
                "approval_status": "not_required",
                "reason": payload.reason,
                "created_at": now,
            }
        )
        await self.audit.log_event(
            business_id=ctx.business_id,
            branch_id=str(vehicle["branch_id"]),
            actor_user_id=ctx.user_id,
            actor_role_key=ctx.role_key,
            action="vehicle.status_changed",
            entity_type="vehicle",
            entity_id=vehicle_id,
            before_summary={"availability_status": current_status},
            after_summary={"availability_status": payload.to_status, "reason": payload.reason},
        )
        return VehicleService.mask_costs_if_unauthorized(serialize_doc(updated), ctx)  # type: ignore[arg-type]

    async def reserve_vehicle(
        self, ctx: TenantContext, vehicle_id: str, payload: InventoryReserveRequest
    ) -> dict[str, Any]:
        vehicle = await self.vehicle_repo.find_by_id(
            ctx.business_id, vehicle_id, allowed_branch_ids=ctx.allowed_branch_ids or None
        )
        if not vehicle:
            raise NotFoundError("Vehicle not found")

        now = utc_now()
        updated = await self.db["vehicles"].find_one_and_update(
            {
                "_id": to_object_id(vehicle_id),
                "business_id": to_object_id(ctx.business_id),
                "availability_status": "available",
                "version": vehicle["version"],
            },
            {
                "$set": {
                    "availability_status": "reserved",
                    "active_reservation": {
                        "lead_id": to_object_id(payload.lead_id) if payload.lead_id else None,
                        "customer_name": payload.customer_name,
                        "reserved_by": to_object_id(ctx.user_id),
                        "expires_at": now + timedelta(hours=payload.expiry_hours),
                    },
                    "updated_by": to_object_id(ctx.user_id),
                    "updated_at": now,
                    "version": vehicle["version"] + 1,
                }
            },
            return_document=True,
        )
        if not updated:
            raise ConflictError("Vehicle is not available for reservation", code="not_available")

        await self.db["inventory_history"].insert_one(
            {
                "business_id": to_object_id(ctx.business_id),
                "branch_id": vehicle["branch_id"],
                "vehicle_id": vehicle["_id"],
                "from_status": "available",
                "to_status": "reserved",
                "reason": payload.reason,
                "reference_type": "reservation",
                "reference_id": payload.lead_id,
                "actor_user_id": to_object_id(ctx.user_id),
                "created_at": now,
            }
        )
        return VehicleService.mask_costs_if_unauthorized(serialize_doc(updated), ctx)  # type: ignore[arg-type]

    async def release_reservation(
        self, ctx: TenantContext, vehicle_id: str, reason: str = "Reservation released"
    ) -> dict[str, Any]:
        return await self.transition_status(
            ctx,
            vehicle_id,
            InventoryTransitionRequest(to_status="available", reason=reason),
            reference_type="reservation",
        )

    async def get_history(self, ctx: TenantContext, vehicle_id: str) -> list[dict[str, Any]]:
        vehicle = await self.vehicle_repo.find_by_id(
            ctx.business_id, vehicle_id, allowed_branch_ids=ctx.allowed_branch_ids or None
        )
        if not vehicle:
            raise NotFoundError("Vehicle not found")

        cursor = self.db["inventory_history"].find(
            {"business_id": to_object_id(ctx.business_id), "vehicle_id": to_object_id(vehicle_id)}
        ).sort("created_at", -1)
        return [serialize_doc(d) for d in await cursor.to_list(length=200)]  # type: ignore[misc]

    async def get_ageing(
        self, ctx: TenantContext, branch_id: str | None = None
    ) -> list[dict[str, Any]]:
        extra: dict[str, Any] = {
            "availability_status": {
                "$in": ["pending_inspection", "under_preparation", "available", "reserved"]
            }
        }
        if branch_id:
            extra["branch_id"] = to_object_id(branch_id)
        query = self.vehicle_repo._scope_filter(
            ctx.business_id, extra_filter=extra, allowed_branch_ids=ctx.allowed_branch_ids or None
        )
        cursor = self.db["vehicles"].find(query)
        docs = await cursor.to_list(length=500)

        now = utc_now()
        buckets: dict[str, list[dict[str, Any]]] = {
            "0_15": [],
            "16_30": [],
            "31_60": [],
            "60_plus": [],
        }
        for d in docs:
            ref_dt = d.get("available_since") or d.get("created_at") or now
            if ref_dt.tzinfo is None:
                ref_dt = ref_dt.replace(tzinfo=timezone.utc)
            days = max(0, (now - ref_dt).days)
            summary = {
                "id": str(d["_id"]),
                "vehicle_code": d["vehicle_code"],
                "brand": d["brand"],
                "model": d["model"],
                "registration_number": d.get("registration_number"),
                "availability_status": d["availability_status"],
                "days_in_stock": days,
            }
            if days <= 15:
                buckets["0_15"].append(summary)
            elif days <= 30:
                buckets["16_30"].append(summary)
            elif days <= 60:
                buckets["31_60"].append(summary)
            else:
                buckets["60_plus"].append(summary)

        return [
            {"bucket": k, "count": len(v), "vehicles": v}
            for k, v in buckets.items()
        ]
