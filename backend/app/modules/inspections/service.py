from typing import Any

from app.core.dependencies import TenantContext
from app.core.exceptions import AppError, NotFoundError, PermissionDeniedError
from app.modules.audit.service import AuditService
from app.modules.inspections.schemas import (
    InspectionCreateRequest,
    InspectionReviewRequest,
    InspectionTemplateCreateRequest,
    InspectionTemplateUpdateRequest,
    InspectionUpdateRequest,
)
from app.modules.vehicles.repository import VehicleRepository
from app.shared.bson_types import serialize_doc, to_object_id, utc_now
from app.shared.pdf_generator import generate_inspection_pdf

DEFAULT_INSPECTION_CATEGORIES: list[dict[str, Any]] = [
    {"category_key": "engine", "label": "Engine", "required": True, "checklist_prompts": ["Cold start", "Engine noise/smoke", "Oil leaks"]},
    {"category_key": "brakes", "label": "Brakes", "required": True, "checklist_prompts": ["Front brake pad/disc", "Rear brake/drum", "ABS/CBS response"]},
    {"category_key": "tyres", "label": "Tyres", "required": True, "checklist_prompts": ["Front tread depth", "Rear tread depth", "Rim alignment"]},
    {"category_key": "battery", "label": "Battery", "required": True, "checklist_prompts": ["Voltage/charge health", "Self-start cranking"]},
    {"category_key": "suspension", "label": "Suspension", "required": True, "checklist_prompts": ["Front fork seals", "Rear shock absorbers"]},
    {"category_key": "electrical_systems", "label": "Electrical systems", "required": True, "checklist_prompts": ["Headlamp/indicators", "Instrument cluster", "Horn & switches"]},
    {"category_key": "body_condition", "label": "Body condition", "required": True, "checklist_prompts": ["Chassis/frame straightness", "Panels/fairing cracks"]},
    {"category_key": "paint_and_exterior", "label": "Paint and exterior", "required": True, "checklist_prompts": ["Original paint vs repaint", "Scratches/rust"]},
    {"category_key": "accident_damage", "label": "Accident damage", "required": True, "checklist_prompts": ["Structural impact signs", "Handlebar alignment"]},
    {"category_key": "documents", "label": "Documents", "required": True, "checklist_prompts": ["RC availability", "Hypothecation NOC", "PUC validity"]},
    {"category_key": "insurance", "label": "Insurance", "required": True, "checklist_prompts": ["Policy active status", "Expiry date & NCB"]},
    {"category_key": "general_condition", "label": "General condition", "required": True, "checklist_prompts": ["Road test ride", "Overall readiness"]},
]


class InspectionService:
    def __init__(self, db: Any) -> None:
        self.db = db
        self.vehicle_repo = VehicleRepository(db)
        self.audit = AuditService(db)

    async def ensure_default_templates(self, business_id: str) -> list[dict[str, Any]]:
        biz_oid = to_object_id(business_id)
        existing = await self.db["inspection_templates"].find({"business_id": biz_oid}).to_list(length=50)
        if existing:
            return [serialize_doc(t) for t in existing]  # type: ignore[misc]

        now = utc_now()
        defaults = [
            {
                "business_id": biz_oid,
                "name": "Standard Used Two-Wheeler Inspection",
                "condition_type": "used",
                "is_default": True,
                "categories": DEFAULT_INSPECTION_CATEGORIES,
                "created_at": now,
                "updated_at": now,
            },
            {
                "business_id": biz_oid,
                "name": "New Two-Wheeler PDI Inspection",
                "condition_type": "new",
                "is_default": True,
                "categories": [
                    c for c in DEFAULT_INSPECTION_CATEGORIES
                    if c["category_key"] not in {"accident_damage"}
                ],
                "created_at": now,
                "updated_at": now,
            },
        ]
        res = await self.db["inspection_templates"].insert_many(defaults)
        for doc, oid in zip(defaults, res.inserted_ids):
            doc["_id"] = oid
        return [serialize_doc(t) for t in defaults]  # type: ignore[misc]

    async def list_templates(self, ctx: TenantContext) -> list[dict[str, Any]]:
        return await self.ensure_default_templates(ctx.business_id)

    async def create_template(
        self, ctx: TenantContext, payload: InspectionTemplateCreateRequest
    ) -> dict[str, Any]:
        await self.ensure_default_templates(ctx.business_id)
        biz_oid = to_object_id(ctx.business_id)
        if payload.is_default:
            await self.db["inspection_templates"].update_many(
                {"business_id": biz_oid, "condition_type": payload.condition_type},
                {"$set": {"is_default": False}},
            )
        now = utc_now()
        doc = {
            "business_id": biz_oid,
            "name": payload.name.strip(),
            "condition_type": payload.condition_type,
            "is_default": payload.is_default,
            "categories": [c.model_dump() for c in payload.categories],
            "created_at": now,
            "updated_at": now,
        }
        res = await self.db["inspection_templates"].insert_one(doc)
        doc["_id"] = res.inserted_id
        return serialize_doc(doc)  # type: ignore[return-value]

    async def update_template(
        self, ctx: TenantContext, template_id: str, payload: InspectionTemplateUpdateRequest
    ) -> dict[str, Any]:
        biz_oid = to_object_id(ctx.business_id)
        existing = await self.db["inspection_templates"].find_one(
            {"_id": to_object_id(template_id), "business_id": biz_oid}
        )
        if not existing:
            raise NotFoundError("Inspection template not found")

        updates: dict[str, Any] = {"updated_at": utc_now()}
        if payload.name is not None:
            updates["name"] = payload.name.strip()
        if payload.categories is not None:
            updates["categories"] = [c.model_dump() for c in payload.categories]
        if payload.is_default is True:
            await self.db["inspection_templates"].update_many(
                {"business_id": biz_oid, "condition_type": existing["condition_type"]},
                {"$set": {"is_default": False}},
            )
            updates["is_default"] = True
        elif payload.is_default is False:
            updates["is_default"] = False

        updated = await self.db["inspection_templates"].find_one_and_update(
            {"_id": to_object_id(template_id), "business_id": biz_oid},
            {"$set": updates},
            return_document=True,
        )
        return serialize_doc(updated)  # type: ignore[return-value]

    async def create_inspection(
        self, ctx: TenantContext, payload: InspectionCreateRequest
    ) -> dict[str, Any]:
        vehicle = await self.vehicle_repo.find_by_id(
            ctx.business_id, payload.vehicle_id, allowed_branch_ids=ctx.allowed_branch_ids or None
        )
        if not vehicle:
            raise NotFoundError("Vehicle not found")

        await self.ensure_default_templates(ctx.business_id)
        biz_oid = to_object_id(ctx.business_id)

        template_doc = None
        if payload.template_id:
            template_doc = await self.db["inspection_templates"].find_one(
                {"_id": to_object_id(payload.template_id), "business_id": biz_oid}
            )
            if not template_doc:
                raise NotFoundError("Inspection template not found")
        else:
            template_doc = await self.db["inspection_templates"].find_one(
                {
                    "business_id": biz_oid,
                    "condition_type": vehicle["condition_type"],
                    "is_default": True,
                }
            )
            if not template_doc:
                template_doc = await self.db["inspection_templates"].find_one(
                    {"business_id": biz_oid}
                )

        inspector_id = payload.inspector_user_id or ctx.user_id
        inspector_user = await self.db["users"].find_one({"_id": to_object_id(inspector_id)})
        if not inspector_user:
            raise NotFoundError("Assigned inspector user not found")

        # Ensure assigned inspector belongs to this business
        membership = await self.db["memberships"].find_one(
            {
                "business_id": biz_oid,
                "user_id": to_object_id(inspector_id),
                "status": "active",
            }
        )
        if not membership:
            raise AppError("Assigned inspector does not hold an active membership in this business")

        now = utc_now()
        categories = [
            {
                "category_key": c["category_key"],
                "label": c["label"],
                "rating": "not_applicable",
                "source_type": "observed",
                "comments": None,
                "image_ids": [],
            }
            for c in (template_doc.get("categories", []) if template_doc else DEFAULT_INSPECTION_CATEGORIES)
        ]

        doc = {
            "business_id": biz_oid,
            "branch_id": vehicle["branch_id"],
            "vehicle_id": vehicle["_id"],
            "template_id": template_doc["_id"] if template_doc else None,
            "inspector_user_id": to_object_id(inspector_id),
            "inspector_name": inspector_user["full_name"],
            "assigned_by": to_object_id(ctx.user_id),
            "inspection_date": payload.inspection_date or now.date().isoformat(),
            "odometer_at_inspection_km": (
                payload.odometer_at_inspection_km
                if payload.odometer_at_inspection_km is not None
                else vehicle.get("odometer_reading_km", 0)
            ),
            "overall_rating": None,
            "summary_notes": None,
            "approval_status": "pending",
            "approved_by": None,
            "approved_at": None,
            "approval_notes": None,
            "categories": categories,
            "discrepancy_count": 0,
            "created_at": now,
            "updated_at": now,
        }
        res = await self.db["inspections"].insert_one(doc)
        doc["_id"] = res.inserted_id

        await self.audit.log_event(
            business_id=ctx.business_id,
            branch_id=str(vehicle["branch_id"]),
            actor_user_id=ctx.user_id,
            actor_role_key=ctx.role_key,
            action="inspection.created",
            entity_type="inspection",
            entity_id=str(doc["_id"]),
            after_summary={"vehicle_id": payload.vehicle_id, "inspector": inspector_user["full_name"]},
        )
        return serialize_doc(doc)  # type: ignore[return-value]

    async def list_inspections(
        self,
        ctx: TenantContext,
        *,
        vehicle_id: str | None = None,
        approval_status: str | None = None,
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"business_id": to_object_id(ctx.business_id)}
        if ctx.allowed_branch_ids:
            query["branch_id"] = {"$in": [to_object_id(b) for b in ctx.allowed_branch_ids]}
        if vehicle_id:
            query["vehicle_id"] = to_object_id(vehicle_id)
        if approval_status:
            query["approval_status"] = approval_status
        cursor = self.db["inspections"].find(query).sort("created_at", -1)
        return [serialize_doc(d) for d in await cursor.to_list(length=200)]  # type: ignore[misc]

    async def get_inspection(self, ctx: TenantContext, inspection_id: str) -> dict[str, Any]:
        query: dict[str, Any] = {
            "_id": to_object_id(inspection_id),
            "business_id": to_object_id(ctx.business_id),
        }
        if ctx.allowed_branch_ids:
            query["branch_id"] = {"$in": [to_object_id(b) for b in ctx.allowed_branch_ids]}
        doc = await self.db["inspections"].find_one(query)
        if not doc:
            raise NotFoundError("Inspection not found")
        return serialize_doc(doc)  # type: ignore[return-value]

    async def update_inspection(
        self, ctx: TenantContext, inspection_id: str, payload: InspectionUpdateRequest
    ) -> dict[str, Any]:
        existing = await self.db["inspections"].find_one(
            {"_id": to_object_id(inspection_id), "business_id": to_object_id(ctx.business_id)}
        )
        if not existing:
            raise NotFoundError("Inspection not found")

        if existing["approval_status"] in {"approved", "rejected"}:
            raise AppError("Cannot modify a finalized inspection")

        if (
            ctx.role_key == "vehicle_inspector"
            and str(existing["inspector_user_id"]) != ctx.user_id
        ):
            raise PermissionDeniedError("Inspectors can only update inspections assigned to them")

        updates: dict[str, Any] = {
            "approval_status": "in_progress"
            if existing["approval_status"] == "pending"
            else existing["approval_status"],
            "updated_at": utc_now(),
        }
        if payload.odometer_at_inspection_km is not None:
            updates["odometer_at_inspection_km"] = payload.odometer_at_inspection_km
        if payload.overall_rating is not None:
            updates["overall_rating"] = payload.overall_rating
        if payload.summary_notes is not None:
            updates["summary_notes"] = payload.summary_notes
        if payload.categories is not None:
            cats = [c.model_dump() for c in payload.categories]
            updates["categories"] = cats
            updates["discrepancy_count"] = sum(1 for c in cats if c.get("rating") == "poor")

        updated = await self.db["inspections"].find_one_and_update(
            {"_id": to_object_id(inspection_id), "business_id": to_object_id(ctx.business_id)},
            {"$set": updates},
            return_document=True,
        )
        return serialize_doc(updated)  # type: ignore[return-value]

    async def submit_inspection(self, ctx: TenantContext, inspection_id: str) -> dict[str, Any]:
        existing = await self.db["inspections"].find_one(
            {"_id": to_object_id(inspection_id), "business_id": to_object_id(ctx.business_id)}
        )
        if not existing:
            raise NotFoundError("Inspection not found")
        if existing["approval_status"] not in {"pending", "in_progress", "revision_requested"}:
            raise AppError(f"Cannot submit inspection from '{existing['approval_status']}' status")

        updated = await self.db["inspections"].find_one_and_update(
            {"_id": to_object_id(inspection_id), "business_id": to_object_id(ctx.business_id)},
            {"$set": {"approval_status": "submitted", "updated_at": utc_now()}},
            return_document=True,
        )
        await self.audit.log_event(
            business_id=ctx.business_id,
            branch_id=str(existing["branch_id"]),
            actor_user_id=ctx.user_id,
            actor_role_key=ctx.role_key,
            action="inspection.submitted",
            entity_type="inspection",
            entity_id=inspection_id,
        )
        return serialize_doc(updated)  # type: ignore[return-value]

    async def review_inspection(
        self, ctx: TenantContext, inspection_id: str, payload: InspectionReviewRequest
    ) -> dict[str, Any]:
        existing = await self.db["inspections"].find_one(
            {"_id": to_object_id(inspection_id), "business_id": to_object_id(ctx.business_id)}
        )
        if not existing:
            raise NotFoundError("Inspection not found")
        if existing["approval_status"] not in {"submitted", "in_progress"}:
            raise AppError("Inspection must be submitted before review")

        now = utc_now()
        updated = await self.db["inspections"].find_one_and_update(
            {"_id": to_object_id(inspection_id), "business_id": to_object_id(ctx.business_id)},
            {
                "$set": {
                    "approval_status": payload.decision,
                    "approved_by": to_object_id(ctx.user_id),
                    "approved_at": now,
                    "approval_notes": payload.approval_notes,
                    "updated_at": now,
                }
            },
            return_document=True,
        )

        # Update vehicle's latest inspection link and odometer if approved
        await self.db["vehicles"].update_one(
            {"_id": existing["vehicle_id"], "business_id": to_object_id(ctx.business_id)},
            {
                "$set": {
                    "latest_inspection_id": existing["_id"],
                    "latest_inspection_status": payload.decision,
                    "updated_at": now,
                }
            },
        )
        await self.db["audit_activity_logs"].insert_one(
            {
                "business_id": to_object_id(ctx.business_id),
                "branch_id": existing["branch_id"],
                "vehicle_id": existing["vehicle_id"],
                "actor_user_id": to_object_id(ctx.user_id),
                "actor_name": ctx.full_name,
                "action_type": "inspection_review",
                "previous_values": {"approval_status": existing["approval_status"]},
                "updated_values": {"approval_status": payload.decision},
                "import_batch_id": None,
                "approval_status": payload.decision,
                "reason": payload.approval_notes or f"Inspection {payload.decision}",
                "created_at": now,
            }
        )
        return serialize_doc(updated)  # type: ignore[return-value]

    async def generate_report_pdf(self, ctx: TenantContext, inspection_id: str) -> bytes:
        inspection = await self.get_inspection(ctx, inspection_id)
        vehicle = await self.db["vehicles"].find_one(
            {"_id": to_object_id(inspection["vehicle_id"]), "business_id": to_object_id(ctx.business_id)}
        )
        business = await self.db["businesses"].find_one({"_id": to_object_id(ctx.business_id)})
        branch = await self.db["branches"].find_one({"_id": to_object_id(inspection["branch_id"])})
        return generate_inspection_pdf(
            business=business or {},
            branch=branch or {},
            vehicle=vehicle or {},
            inspection=inspection,
        )
