import hashlib
import uuid
from typing import Any

from app.core.config import get_settings
from app.core.dependencies import TenantContext
from app.core.exceptions import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.core.storage import get_storage_backend
from app.modules.audit.service import AuditService
from app.modules.vehicles.repository import VehicleRepository, normalize_identifier
from app.modules.vehicles.schemas import (
    DuplicateCheckRequest,
    VehicleCreateRequest,
    VehicleUpdateRequest,
)
from app.shared.bson_types import serialize_doc, to_object_id, utc_now

ALLOWED_IMAGE_MIMES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_DOC_MIMES = {"application/pdf", "image/jpeg", "image/png"}


class VehicleService:
    def __init__(self, db: Any) -> None:
        self.db = db
        self.repo = VehicleRepository(db)
        self.audit = AuditService(db)
        self.storage = get_storage_backend()

    @staticmethod
    def mask_costs_if_unauthorized(doc: dict[str, Any], ctx: TenantContext) -> dict[str, Any]:
        if "vehicles:read_cost" not in ctx.permissions:
            doc["purchase_price_paise"] = None
            doc["refurbishment_cost_paise"] = None
            doc["other_expense_paise"] = None
        return doc

    async def _validate_branch_access(self, ctx: TenantContext, branch_id: str) -> None:
        branch_oid = to_object_id(branch_id)
        branch = await self.db["branches"].find_one(
            {"_id": branch_oid, "business_id": to_object_id(ctx.business_id)}
        )
        if not branch:
            raise AppError("Branch does not belong to this business")
        if ctx.allowed_branch_ids and branch_id not in ctx.allowed_branch_ids:
            raise PermissionDeniedError("You do not have access to this branch")

    async def check_duplicates(
        self, ctx: TenantContext, payload: DuplicateCheckRequest
    ) -> dict[str, Any]:
        conflicts = await self.repo.find_duplicates(
            ctx.business_id,
            reg_norm=normalize_identifier(payload.registration_number),
            chassis_norm=normalize_identifier(payload.chassis_number),
            engine_norm=normalize_identifier(payload.engine_number),
            exclude_vehicle_id=payload.exclude_vehicle_id,
        )
        return {"has_duplicates": len(conflicts) > 0, "conflicts": conflicts}

    async def create_vehicle(
        self, ctx: TenantContext, payload: VehicleCreateRequest
    ) -> dict[str, Any]:
        await self._validate_branch_access(ctx, payload.branch_id)

        reg_norm = normalize_identifier(payload.registration_number)
        chassis_norm = normalize_identifier(payload.chassis_number)
        engine_norm = normalize_identifier(payload.engine_number)

        conflicts = await self.repo.find_duplicates(
            ctx.business_id,
            reg_norm=reg_norm,
            chassis_norm=chassis_norm,
            engine_norm=engine_norm,
        )
        if conflicts:
            raise ConflictError(
                f"Duplicate vehicle identifier detected ({conflicts[0]['field']})",
                code="duplicate_vehicle",
                details={"conflicts": conflicts},
            )

        default_status = (
            "pending_inspection" if payload.condition_type == "used" else "available"
        )
        status = payload.availability_status or default_status
        now = utc_now()
        code = await self.repo.next_vehicle_code(ctx.business_id)

        doc: dict[str, Any] = {
            "branch_id": to_object_id(payload.branch_id),
            "vehicle_code": code,
            "category": payload.category,
            "condition_type": payload.condition_type,
            "brand": payload.brand.strip(),
            "model": payload.model.strip(),
            "variant": payload.variant.strip() if payload.variant else None,
            "manufacturing_year": payload.manufacturing_year,
            "registration_number": payload.registration_number.strip().upper()
            if payload.registration_number and payload.registration_number.strip()
            else None,
            "engine_number": payload.engine_number.strip().upper()
            if payload.engine_number and payload.engine_number.strip()
            else None,
            "chassis_number": payload.chassis_number.strip().upper()
            if payload.chassis_number and payload.chassis_number.strip()
            else None,
            "fuel_type": payload.fuel_type,
            "colour": payload.colour.strip(),
            "odometer_reading_km": payload.odometer_reading_km,
            "ownership_info": payload.ownership_info.model_dump(),
            "acquisition_date": payload.acquisition_date,
            "purchase_price_paise": payload.purchase_price_paise,
            "refurbishment_cost_paise": payload.refurbishment_cost_paise,
            "other_expense_paise": payload.other_expense_paise,
            "selling_price_paise": payload.selling_price_paise,
            "description": payload.description,
            "availability_status": status,
            "available_since": now if status == "available" else None,
            "public_catalogue_approved": payload.public_catalogue_approved,
            "latest_inspection_id": None,
            "latest_inspection_status": None,
            "image_count": 0,
            "document_count": 0,
            "version": 1,
            "created_by": to_object_id(ctx.user_id),
            "updated_by": to_object_id(ctx.user_id),
            "created_at": now,
            "updated_at": now,
        }
        # Only set normalized keys when non-null so MongoDB partial unique index skips nulls cleanly
        if reg_norm:
            doc["registration_number_norm"] = reg_norm
        if chassis_norm:
            doc["chassis_number_norm"] = chassis_norm
        if engine_norm:
            doc["engine_number_norm"] = engine_norm

        created = await self.repo.insert_scoped(ctx.business_id, doc)

        await self.db["inventory_history"].insert_one(
            {
                "business_id": to_object_id(ctx.business_id),
                "branch_id": to_object_id(payload.branch_id),
                "vehicle_id": created["_id"],
                "from_status": None,
                "to_status": status,
                "reason": "Initial vehicle entry",
                "reference_type": "manual",
                "reference_id": None,
                "actor_user_id": to_object_id(ctx.user_id),
                "created_at": now,
            }
        )
        await self.audit.log_event(
            business_id=ctx.business_id,
            branch_id=payload.branch_id,
            actor_user_id=ctx.user_id,
            actor_role_key=ctx.role_key,
            action="vehicle.created",
            entity_type="vehicle",
            entity_id=str(created["_id"]),
            after_summary={"vehicle_code": code, "status": status, "condition_type": payload.condition_type},
        )
        return self.mask_costs_if_unauthorized(serialize_doc(created), ctx)  # type: ignore[arg-type]

    async def list_vehicles(
        self,
        ctx: TenantContext,
        *,
        branch_id: str | None = None,
        category: str | None = None,
        condition_type: str | None = None,
        availability_status: str | None = None,
        brand: str | None = None,
        min_price_paise: int | None = None,
        max_price_paise: int | None = None,
        search: str | None = None,
    ) -> list[dict[str, Any]]:
        if branch_id and ctx.allowed_branch_ids and branch_id not in ctx.allowed_branch_ids:
            raise PermissionDeniedError("You do not have access to the requested branch")

        items = await self.repo.list_vehicles(
            ctx.business_id,
            allowed_branch_ids=ctx.allowed_branch_ids or None,
            branch_id=branch_id,
            category=category,
            condition_type=condition_type,
            availability_status=availability_status,
            brand=brand,
            min_price_paise=min_price_paise,
            max_price_paise=max_price_paise,
            search=search,
        )
        return [self.mask_costs_if_unauthorized(item, ctx) for item in items]

    async def get_vehicle(self, ctx: TenantContext, vehicle_id: str) -> dict[str, Any]:
        doc = await self.repo.find_by_id(
            ctx.business_id,
            vehicle_id,
            allowed_branch_ids=ctx.allowed_branch_ids or None,
        )
        if not doc:
            raise NotFoundError("Vehicle not found")
        return self.mask_costs_if_unauthorized(serialize_doc(doc), ctx)  # type: ignore[arg-type]

    async def update_vehicle(
        self, ctx: TenantContext, vehicle_id: str, payload: VehicleUpdateRequest
    ) -> dict[str, Any]:
        existing = await self.repo.find_by_id(
            ctx.business_id,
            vehicle_id,
            allowed_branch_ids=ctx.allowed_branch_ids or None,
        )
        if not existing:
            raise NotFoundError("Vehicle not found")

        if payload.expected_version is not None and existing["version"] != payload.expected_version:
            raise ConflictError(
                "Vehicle record has been modified by another user",
                code="version_conflict",
                details={"server_version": existing["version"]},
            )

        updates = payload.model_dump(exclude_none=True, exclude={"expected_version"})
        if not updates:
            raise AppError("No fields provided to update")

        if "branch_id" in updates:
            await self._validate_branch_access(ctx, updates["branch_id"])
            updates["branch_id"] = to_object_id(updates["branch_id"])

        reg_norm = normalize_identifier(updates.get("registration_number")) if "registration_number" in updates else None
        chassis_norm = normalize_identifier(updates.get("chassis_number")) if "chassis_number" in updates else None
        engine_norm = normalize_identifier(updates.get("engine_number")) if "engine_number" in updates else None

        if reg_norm or chassis_norm or engine_norm:
            conflicts = await self.repo.find_duplicates(
                ctx.business_id,
                reg_norm=reg_norm,
                chassis_norm=chassis_norm,
                engine_norm=engine_norm,
                exclude_vehicle_id=vehicle_id,
            )
            if conflicts:
                raise ConflictError(
                    f"Duplicate vehicle identifier detected ({conflicts[0]['field']})",
                    code="duplicate_vehicle",
                    details={"conflicts": conflicts},
                )
        if reg_norm:
            updates["registration_number"] = updates["registration_number"].strip().upper()
            updates["registration_number_norm"] = reg_norm
        if chassis_norm:
            updates["chassis_number"] = updates["chassis_number"].strip().upper()
            updates["chassis_number_norm"] = chassis_norm
        if engine_norm:
            updates["engine_number"] = updates["engine_number"].strip().upper()
            updates["engine_number_norm"] = engine_norm

        now = utc_now()
        updates["updated_by"] = to_object_id(ctx.user_id)
        updates["updated_at"] = now
        updates["version"] = existing["version"] + 1

        updated = await self.db["vehicles"].find_one_and_update(
            {
                "_id": to_object_id(vehicle_id),
                "business_id": to_object_id(ctx.business_id),
                "version": existing["version"],
            },
            {"$set": updates},
            return_document=True,
        )
        if not updated:
            raise ConflictError("Concurrent vehicle update detected", code="version_conflict")

        await self.audit.log_event(
            business_id=ctx.business_id,
            branch_id=str(updated["branch_id"]),
            actor_user_id=ctx.user_id,
            actor_role_key=ctx.role_key,
            action="vehicle.updated",
            entity_type="vehicle",
            entity_id=vehicle_id,
            after_summary={"updated_fields": sorted(updates.keys()), "version": updated["version"]},
        )
        return self.mask_costs_if_unauthorized(serialize_doc(updated), ctx)  # type: ignore[arg-type]

    async def upload_image(
        self,
        ctx: TenantContext,
        vehicle_id: str,
        *,
        filename: str,
        content_type: str,
        data: bytes,
        context: str = "vehicle_gallery",
        inspection_id: str | None = None,
        inspection_category: str | None = None,
        is_primary: bool = False,
    ) -> dict[str, Any]:
        vehicle = await self.repo.find_by_id(
            ctx.business_id, vehicle_id, allowed_branch_ids=ctx.allowed_branch_ids or None
        )
        if not vehicle:
            raise NotFoundError("Vehicle not found")

        if content_type not in ALLOWED_IMAGE_MIMES:
            raise AppError(f"Unsupported image type: {content_type}")
        max_bytes = get_settings().max_upload_size_mb * 1024 * 1024
        if len(data) > max_bytes or len(data) == 0:
            raise AppError(f"Image size must be between 1 byte and {get_settings().max_upload_size_mb} MB")

        ext = "jpg" if content_type == "image/jpeg" else content_type.split("/")[-1]
        object_path = f"{ctx.business_id}/vehicles/{vehicle_id}/images/{uuid.uuid4().hex}.{ext}"
        await self.storage.save_bytes_direct(object_path, data, content_type)

        if is_primary:
            await self.db["vehicle_images"].update_many(
                {"business_id": to_object_id(ctx.business_id), "vehicle_id": to_object_id(vehicle_id)},
                {"$set": {"is_primary": False}},
            )

        now = utc_now()
        img_doc = {
            "business_id": to_object_id(ctx.business_id),
            "branch_id": vehicle["branch_id"],
            "vehicle_id": to_object_id(vehicle_id),
            "inspection_id": to_object_id(inspection_id) if inspection_id else None,
            "context": context,
            "inspection_category": inspection_category,
            "storage_bucket": get_settings().supabase_storage_bucket,
            "storage_path": object_path,
            "mime_type": content_type,
            "size_bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "is_primary": is_primary,
            "is_public_catalogue": False,
            "uploaded_by": to_object_id(ctx.user_id),
            "created_at": now,
        }
        res = await self.db["vehicle_images"].insert_one(img_doc)
        img_doc["_id"] = res.inserted_id

        img_count = await self.db["vehicle_images"].count_documents(
            {"business_id": to_object_id(ctx.business_id), "vehicle_id": to_object_id(vehicle_id)}
        )
        await self.db["vehicles"].update_one(
            {"_id": to_object_id(vehicle_id)},
            {"$set": {"image_count": img_count, "updated_at": now}},
        )
        signed_url = await self.storage.create_signed_read_url(
            object_path, get_settings().signed_url_expire_seconds
        )
        return {
            "id": str(img_doc["_id"]),
            "vehicle_id": vehicle_id,
            "context": context,
            "mime_type": content_type,
            "size_bytes": len(data),
            "is_primary": is_primary,
            "signed_url": signed_url,
            "created_at": now,
        }

    async def list_images(self, ctx: TenantContext, vehicle_id: str) -> list[dict[str, Any]]:
        vehicle = await self.repo.find_by_id(
            ctx.business_id, vehicle_id, allowed_branch_ids=ctx.allowed_branch_ids or None
        )
        if not vehicle:
            raise NotFoundError("Vehicle not found")

        cursor = self.db["vehicle_images"].find(
            {"business_id": to_object_id(ctx.business_id), "vehicle_id": to_object_id(vehicle_id)}
        ).sort("created_at", 1)
        docs = await cursor.to_list(length=100)
        ttl = get_settings().signed_url_expire_seconds
        out: list[dict[str, Any]] = []
        for d in docs:
            out.append(
                {
                    "id": str(d["_id"]),
                    "vehicle_id": vehicle_id,
                    "context": d.get("context"),
                    "mime_type": d["mime_type"],
                    "size_bytes": d["size_bytes"],
                    "is_primary": d.get("is_primary", False),
                    "signed_url": await self.storage.create_signed_read_url(d["storage_path"], ttl),
                    "created_at": d["created_at"],
                }
            )
        return out

    async def upload_document(
        self,
        ctx: TenantContext,
        vehicle_id: str,
        *,
        document_type: str,
        title: str,
        content_type: str,
        data: bytes,
        expiry_date: str | None = None,
    ) -> dict[str, Any]:
        vehicle = await self.repo.find_by_id(
            ctx.business_id, vehicle_id, allowed_branch_ids=ctx.allowed_branch_ids or None
        )
        if not vehicle:
            raise NotFoundError("Vehicle not found")

        if content_type not in ALLOWED_DOC_MIMES:
            raise AppError(f"Unsupported document type: {content_type}")
        max_bytes = get_settings().max_upload_size_mb * 1024 * 1024
        if len(data) > max_bytes or len(data) == 0:
            raise AppError(f"Document size must be between 1 byte and {get_settings().max_upload_size_mb} MB")

        ext = "pdf" if content_type == "application/pdf" else content_type.split("/")[-1]
        object_path = f"{ctx.business_id}/vehicles/{vehicle_id}/docs/{uuid.uuid4().hex}.{ext}"
        await self.storage.save_bytes_direct(object_path, data, content_type)

        now = utc_now()
        doc_record = {
            "business_id": to_object_id(ctx.business_id),
            "branch_id": vehicle["branch_id"],
            "vehicle_id": to_object_id(vehicle_id),
            "document_type": document_type,
            "title": title.strip(),
            "storage_bucket": get_settings().supabase_storage_bucket,
            "storage_path": object_path,
            "mime_type": content_type,
            "size_bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "expiry_date": expiry_date,
            "verified_status": "unverified",
            "uploaded_by": to_object_id(ctx.user_id),
            "created_at": now,
        }
        res = await self.db["vehicle_documents"].insert_one(doc_record)
        doc_record["_id"] = res.inserted_id

        doc_count = await self.db["vehicle_documents"].count_documents(
            {"business_id": to_object_id(ctx.business_id), "vehicle_id": to_object_id(vehicle_id)}
        )
        await self.db["vehicles"].update_one(
            {"_id": to_object_id(vehicle_id)},
            {"$set": {"document_count": doc_count, "updated_at": now}},
        )
        await self.audit.log_event(
            business_id=ctx.business_id,
            branch_id=str(vehicle["branch_id"]),
            actor_user_id=ctx.user_id,
            actor_role_key=ctx.role_key,
            action="document.uploaded",
            entity_type="vehicle_document",
            entity_id=str(doc_record["_id"]),
            after_summary={"vehicle_id": vehicle_id, "document_type": document_type},
        )
        signed_url = await self.storage.create_signed_read_url(
            object_path, get_settings().signed_url_expire_seconds
        )
        return {
            "id": str(doc_record["_id"]),
            "vehicle_id": vehicle_id,
            "document_type": document_type,
            "title": doc_record["title"],
            "mime_type": content_type,
            "size_bytes": len(data),
            "signed_url": signed_url,
            "created_at": now,
        }

    async def list_documents(self, ctx: TenantContext, vehicle_id: str) -> list[dict[str, Any]]:
        vehicle = await self.repo.find_by_id(
            ctx.business_id, vehicle_id, allowed_branch_ids=ctx.allowed_branch_ids or None
        )
        if not vehicle:
            raise NotFoundError("Vehicle not found")

        cursor = self.db["vehicle_documents"].find(
            {"business_id": to_object_id(ctx.business_id), "vehicle_id": to_object_id(vehicle_id)}
        ).sort("created_at", -1)
        docs = await cursor.to_list(length=100)
        ttl = get_settings().signed_url_expire_seconds
        out: list[dict[str, Any]] = []
        for d in docs:
            out.append(
                {
                    "id": str(d["_id"]),
                    "vehicle_id": vehicle_id,
                    "document_type": d["document_type"],
                    "title": d["title"],
                    "mime_type": d["mime_type"],
                    "size_bytes": d["size_bytes"],
                    "signed_url": await self.storage.create_signed_read_url(d["storage_path"], ttl),
                    "created_at": d["created_at"],
                }
            )
        return out
