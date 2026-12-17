from datetime import timedelta
from typing import Any

from app.core.dependencies import TenantContext
from app.core.exceptions import NotFoundError
from app.modules.service.schemas import ServiceRecordCreateRequest, ServiceRecordUpdateRequest
from app.shared.bson_types import serialize_doc, to_object_id, utc_now


class ServiceManagementService:
    def __init__(self, db: Any) -> None:
        self.db = db

    async def create_record(
        self, ctx: TenantContext, payload: ServiceRecordCreateRequest
    ) -> dict[str, Any]:
        biz_oid = to_object_id(ctx.business_id)
        customer = await self.db["customers"].find_one(
            {"_id": to_object_id(payload.customer_id), "business_id": biz_oid}
        )
        if not customer:
            raise NotFoundError("Customer not found")

        vehicle_snapshot = {
            "registration_number": payload.vehicle_registration,
            "brand_model": payload.vehicle_brand_model or "Two-Wheeler",
        }
        vehicle_oid = None
        if payload.vehicle_id:
            vehicle = await self.db["vehicles"].find_one(
                {"_id": to_object_id(payload.vehicle_id), "business_id": biz_oid}
            )
            if not vehicle:
                raise NotFoundError("Vehicle not found")
            vehicle_oid = vehicle["_id"]
            vehicle_snapshot = {
                "registration_number": vehicle.get("registration_number"),
                "brand_model": f"{vehicle['brand']} {vehicle['model']}",
            }

        work_items = [w.model_dump() for w in payload.work_items]
        total_cost = sum(w["parts_cost_paise"] + w["labour_cost_paise"] for w in work_items)
        count = await self.db["service_records"].count_documents({"business_id": biz_oid})
        now = utc_now()

        doc = {
            "business_id": biz_oid,
            "branch_id": to_object_id(payload.branch_id),
            "service_number": f"SRV-{count + 1:06d}",
            "vehicle_id": vehicle_oid,
            "vehicle_snapshot": vehicle_snapshot,
            "customer_id": customer["_id"],
            "service_type": payload.service_type,
            "appointment_date": payload.appointment_date,
            "completed_date": None,
            "odometer_km": payload.odometer_km,
            "status": "scheduled",
            "assigned_staff_id": (
                to_object_id(payload.assigned_staff_id) if payload.assigned_staff_id else None
            ),
            "work_items": work_items,
            "total_cost_paise": total_cost,
            "next_service_due_date": payload.next_service_due_date,
            "next_service_due_km": payload.next_service_due_km,
            "insurance_expiry_date": payload.insurance_expiry_date,
            "warranty_expiry_date": payload.warranty_expiry_date,
            "customer_feedback": {"rating": None, "comment": None, "complaint_status": "none"},
            "created_by": to_object_id(ctx.user_id),
            "created_at": now,
            "updated_at": now,
        }
        res = await self.db["service_records"].insert_one(doc)
        doc["_id"] = res.inserted_id
        out = serialize_doc(doc) or {}
        out["customer_name"] = customer["name"]
        return out

    async def list_records(
        self, ctx: TenantContext, status_filter: str | None = None
    ) -> list[dict[str, Any]]:
        biz_oid = to_object_id(ctx.business_id)
        query: dict[str, Any] = {"business_id": biz_oid}
        if ctx.allowed_branch_ids:
            query["branch_id"] = {"$in": [to_object_id(b) for b in ctx.allowed_branch_ids]}
        if status_filter:
            query["status"] = status_filter

        records = await self.db["service_records"].find(query).sort("created_at", -1).to_list(length=300)
        cust_ids = list({r["customer_id"] for r in records})
        custs = {
            str(c["_id"]): c
            for c in (
                await self.db["customers"].find({"_id": {"$in": cust_ids}}).to_list(length=len(cust_ids))
                if cust_ids
                else []
            )
        }
        out: list[dict[str, Any]] = []
        for r in records:
            d = serialize_doc(r) or {}
            d["customer_name"] = custs.get(str(r["customer_id"]), {}).get("name")
            out.append(d)
        return out

    async def update_record(
        self, ctx: TenantContext, record_id: str, payload: ServiceRecordUpdateRequest
    ) -> dict[str, Any]:
        biz_oid = to_object_id(ctx.business_id)
        existing = await self.db["service_records"].find_one(
            {"_id": to_object_id(record_id), "business_id": biz_oid}
        )
        if not existing:
            raise NotFoundError("Service record not found")

        updates = payload.model_dump(exclude_none=True)
        if "work_items" in updates:
            updates["total_cost_paise"] = sum(
                w["parts_cost_paise"] + w["labour_cost_paise"] for w in updates["work_items"]
            )
        now = utc_now()
        if updates.get("status") == "completed" and not existing.get("completed_date"):
            updates["completed_date"] = now.date().isoformat()
        updates["updated_at"] = now

        updated = await self.db["service_records"].find_one_and_update(
            {"_id": existing["_id"], "business_id": biz_oid},
            {"$set": updates},
            return_document=True,
        )
        return serialize_doc(updated)  # type: ignore[return-value]

    async def list_reminders(
        self, ctx: TenantContext, days_ahead: int = 30
    ) -> list[dict[str, Any]]:
        biz_oid = to_object_id(ctx.business_id)
        query: dict[str, Any] = {"business_id": biz_oid}
        if ctx.allowed_branch_ids:
            query["branch_id"] = {"$in": [to_object_id(b) for b in ctx.allowed_branch_ids]}

        records = await self.db["service_records"].find(query).to_list(length=500)
        cust_ids = list({r["customer_id"] for r in records})
        custs = {
            str(c["_id"]): c
            for c in (
                await self.db["customers"].find({"_id": {"$in": cust_ids}}).to_list(length=len(cust_ids))
                if cust_ids
                else []
            )
        }

        cutoff = (utc_now() + timedelta(days=days_ahead)).date().isoformat()
        reminders: list[dict[str, Any]] = []
        for r in records:
            c = custs.get(str(r["customer_id"]), {})
            snap = r.get("vehicle_snapshot", {})
            label = f"{snap.get('brand_model', 'Vehicle')} ({snap.get('registration_number') or 'Unregistered'})"
            if r.get("next_service_due_date") and r["next_service_due_date"] <= cutoff:
                reminders.append(
                    {
                        "service_record_id": str(r["_id"]),
                        "reminder_type": "service_due",
                        "due_date": r["next_service_due_date"],
                        "customer_id": str(r["customer_id"]),
                        "customer_name": c.get("name"),
                        "customer_mobile": c.get("mobile_number"),
                        "vehicle_label": label,
                    }
                )
            if r.get("insurance_expiry_date") and r["insurance_expiry_date"] <= cutoff:
                reminders.append(
                    {
                        "service_record_id": str(r["_id"]),
                        "reminder_type": "insurance_expiry",
                        "due_date": r["insurance_expiry_date"],
                        "customer_id": str(r["customer_id"]),
                        "customer_name": c.get("name"),
                        "customer_mobile": c.get("mobile_number"),
                        "vehicle_label": label,
                    }
                )
        reminders.sort(key=lambda x: x["due_date"])
        return reminders
