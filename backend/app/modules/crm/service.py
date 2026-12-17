import re
from typing import Any

from app.core.dependencies import TenantContext
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.modules.audit.service import AuditService
from app.modules.auth.service import normalize_mobile
from app.modules.crm.schemas import (
    CustomerCreateRequest,
    CustomerUpdateRequest,
    InteractionCreateRequest,
    LeadCreateRequest,
    LeadUpdateRequest,
)
from app.shared.bson_types import serialize_doc, to_object_id, utc_now


class CRMService:
    def __init__(self, db: Any) -> None:
        self.db = db
        self.audit = AuditService(db)

    @staticmethod
    def _has_all_crm_access(ctx: TenantContext) -> bool:
        return "crm:read_all" in ctx.permissions

    async def create_customer(
        self, ctx: TenantContext, payload: CustomerCreateRequest
    ) -> dict[str, Any]:
        biz_oid = to_object_id(ctx.business_id)
        if ctx.allowed_branch_ids and payload.branch_id not in ctx.allowed_branch_ids:
            raise PermissionDeniedError("Branch access denied")

        mobile_norm = normalize_mobile(payload.mobile_number)
        if not mobile_norm:
            raise ConflictError("Invalid mobile number")

        existing = await self.db["customers"].find_one(
            {"business_id": biz_oid, "mobile_number_norm": mobile_norm}
        )
        if existing:
            raise ConflictError(
                f"Customer with mobile {mobile_norm} already exists",
                code="duplicate_customer",
                details={"existing_customer_id": str(existing["_id"])},
            )

        now = utc_now()
        doc = {
            "business_id": biz_oid,
            "branch_id": to_object_id(payload.branch_id),
            "name": payload.name.strip(),
            "mobile_number": mobile_norm,
            "mobile_number_norm": mobile_norm,
            "email": payload.email.lower() if payload.email else None,
            "location": payload.location.model_dump(),
            "preferred_vehicle_type": payload.preferred_vehicle_type,
            "notes": payload.notes,
            "created_by": to_object_id(ctx.user_id),
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        res = await self.db["customers"].insert_one(doc)
        doc["_id"] = res.inserted_id
        return serialize_doc(doc)  # type: ignore[return-value]

    async def list_customers(
        self, ctx: TenantContext, search: str | None = None
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"business_id": to_object_id(ctx.business_id)}
        if ctx.allowed_branch_ids:
            query["branch_id"] = {"$in": [to_object_id(b) for b in ctx.allowed_branch_ids]}
        if not self._has_all_crm_access(ctx):
            # Sales Executive without crm:read_all sees customers they created or are assigned to
            assigned_leads = await self.db["leads"].find(
                {
                    "business_id": to_object_id(ctx.business_id),
                    "assigned_salesperson_id": to_object_id(ctx.user_id),
                }
            ).to_list(length=500)
            allowed_cust_ids = [l["customer_id"] for l in assigned_leads]
            query["$or"] = [
                {"created_by": to_object_id(ctx.user_id)},
                {"_id": {"$in": allowed_cust_ids}},
            ]
        if search:
            pat = re.escape(search.strip())
            search_clause = {
                "$or": [
                    {"name": {"$regex": pat, "$options": "i"}},
                    {"mobile_number": {"$regex": pat, "$options": "i"}},
                ]
            }
            if "$or" in query:
                query = {"$and": [query, search_clause]}
            else:
                query.update(search_clause)

        cursor = self.db["customers"].find(query).sort("created_at", -1).limit(200)
        return [serialize_doc(d) for d in await cursor.to_list(length=200)]  # type: ignore[misc]

    async def update_customer(
        self, ctx: TenantContext, customer_id: str, payload: CustomerUpdateRequest
    ) -> dict[str, Any]:
        biz_oid = to_object_id(ctx.business_id)
        existing = await self.db["customers"].find_one(
            {"_id": to_object_id(customer_id), "business_id": biz_oid}
        )
        if not existing:
            raise NotFoundError("Customer not found")

        updates = payload.model_dump(exclude_none=True)
        if "mobile_number" in updates:
            mobile_norm = normalize_mobile(updates["mobile_number"])
            dup = await self.db["customers"].find_one(
                {
                    "business_id": biz_oid,
                    "mobile_number_norm": mobile_norm,
                    "_id": {"$ne": existing["_id"]},
                }
            )
            if dup:
                raise ConflictError("Another customer already uses this mobile number")
            updates["mobile_number"] = mobile_norm
            updates["mobile_number_norm"] = mobile_norm
        if "email" in updates:
            updates["email"] = updates["email"].lower()
        updates["updated_at"] = utc_now()

        updated = await self.db["customers"].find_one_and_update(
            {"_id": existing["_id"], "business_id": biz_oid},
            {"$set": updates},
            return_document=True,
        )
        return serialize_doc(updated)  # type: ignore[return-value]

    async def create_lead(self, ctx: TenantContext, payload: LeadCreateRequest) -> dict[str, Any]:
        biz_oid = to_object_id(ctx.business_id)
        customer = await self.db["customers"].find_one(
            {"_id": to_object_id(payload.customer_id), "business_id": biz_oid}
        )
        if not customer:
            raise NotFoundError("Customer not found")

        assigned_id = payload.assigned_salesperson_id or ctx.user_id
        now = utc_now()
        doc = {
            "business_id": biz_oid,
            "branch_id": to_object_id(payload.branch_id),
            "customer_id": customer["_id"],
            "interested_vehicle_id": (
                to_object_id(payload.interested_vehicle_id)
                if payload.interested_vehicle_id
                else None
            ),
            "interested_brand": payload.interested_brand,
            "interested_model": payload.interested_model,
            "preferred_vehicle_type": payload.preferred_vehicle_type,
            "budget_min_paise": payload.budget_min_paise,
            "budget_max_paise": payload.budget_max_paise,
            "lead_source": payload.lead_source,
            "assigned_salesperson_id": to_object_id(assigned_id),
            "lead_status": "new",
            "lost_reason": None,
            "follow_up_date": payload.follow_up_date,
            "notes": payload.notes,
            "interactions": [],
            "created_by": to_object_id(ctx.user_id),
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        res = await self.db["leads"].insert_one(doc)
        doc["_id"] = res.inserted_id
        out = serialize_doc(doc) or {}
        out["customer_name"] = customer["name"]
        out["customer_mobile"] = customer["mobile_number"]
        return out

    async def list_leads(
        self, ctx: TenantContext, lead_status: str | None = None
    ) -> list[dict[str, Any]]:
        biz_oid = to_object_id(ctx.business_id)
        query: dict[str, Any] = {"business_id": biz_oid}
        if ctx.allowed_branch_ids:
            query["branch_id"] = {"$in": [to_object_id(b) for b in ctx.allowed_branch_ids]}
        if not self._has_all_crm_access(ctx):
            query["assigned_salesperson_id"] = to_object_id(ctx.user_id)
        if lead_status:
            query["lead_status"] = lead_status

        leads = await self.db["leads"].find(query).sort("created_at", -1).to_list(length=300)
        cust_ids = list({l["customer_id"] for l in leads})
        custs = (
            await self.db["customers"].find({"_id": {"$in": cust_ids}}).to_list(length=len(cust_ids))
            if cust_ids
            else []
        )
        cust_map = {str(c["_id"]): c for c in custs}

        out: list[dict[str, Any]] = []
        for l in leads:
            s = serialize_doc(l) or {}
            c = cust_map.get(str(l["customer_id"]), {})
            s["customer_name"] = c.get("name")
            s["customer_mobile"] = c.get("mobile_number")
            out.append(s)
        return out

    async def update_lead(
        self, ctx: TenantContext, lead_id: str, payload: LeadUpdateRequest
    ) -> dict[str, Any]:
        biz_oid = to_object_id(ctx.business_id)
        existing = await self.db["leads"].find_one(
            {"_id": to_object_id(lead_id), "business_id": biz_oid}
        )
        if not existing:
            raise NotFoundError("Lead not found")
        if not self._has_all_crm_access(ctx) and str(existing["assigned_salesperson_id"]) != ctx.user_id:
            raise PermissionDeniedError("You can only update leads assigned to you")

        updates = payload.model_dump(exclude_none=True)
        if "assigned_salesperson_id" in updates:
            updates["assigned_salesperson_id"] = to_object_id(updates["assigned_salesperson_id"])
        if "interested_vehicle_id" in updates:
            updates["interested_vehicle_id"] = to_object_id(updates["interested_vehicle_id"])
        updates["updated_at"] = utc_now()

        updated = await self.db["leads"].find_one_and_update(
            {"_id": existing["_id"], "business_id": biz_oid},
            {"$set": updates},
            return_document=True,
        )
        cust = await self.db["customers"].find_one({"_id": updated["customer_id"]})  # type: ignore[index]
        out = serialize_doc(updated) or {}
        if cust:
            out["customer_name"] = cust["name"]
            out["customer_mobile"] = cust["mobile_number"]
        return out

    async def add_interaction(
        self, ctx: TenantContext, lead_id: str, payload: InteractionCreateRequest
    ) -> dict[str, Any]:
        biz_oid = to_object_id(ctx.business_id)
        existing = await self.db["leads"].find_one(
            {"_id": to_object_id(lead_id), "business_id": biz_oid}
        )
        if not existing:
            raise NotFoundError("Lead not found")
        if not self._has_all_crm_access(ctx) and str(existing["assigned_salesperson_id"]) != ctx.user_id:
            raise PermissionDeniedError("You can only log interactions on your assigned leads")

        now = utc_now()
        entry = {
            "actor_user_id": ctx.user_id,
            "actor_name": ctx.full_name,
            "channel": payload.channel,
            "summary": payload.summary.strip(),
            "created_at": now,
        }
        interactions = list(existing.get("interactions", []))
        interactions.append(entry)
        # Keep bounded to last 50 interactions on lead doc
        interactions = interactions[-50:]

        updated = await self.db["leads"].find_one_and_update(
            {"_id": existing["_id"], "business_id": biz_oid},
            {"$set": {"interactions": interactions, "updated_at": now}},
            return_document=True,
        )
        cust = await self.db["customers"].find_one({"_id": updated["customer_id"]})  # type: ignore[index]
        out = serialize_doc(updated) or {}
        if cust:
            out["customer_name"] = cust["name"]
            out["customer_mobile"] = cust["mobile_number"]
        return out
