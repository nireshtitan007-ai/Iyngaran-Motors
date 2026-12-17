from decimal import Decimal, InvalidOperation
from typing import Any

from app.core.dependencies import TenantContext
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.modules.audit.service import AuditService
from app.modules.inventory_audit.excel_csv import (
    build_error_report,
    build_import_template,
    build_inventory_export,
    parse_tabular_upload,
)
from app.modules.inventory_audit.schemas import (
    ApprovalReviewRequest,
    AuditRecordUpsertRequest,
    AuditSessionCreateRequest,
    ImportConfirmRequest,
)
from app.modules.vehicles.repository import VehicleRepository, normalize_identifier
from app.shared.bson_types import serialize_doc, to_object_id, utc_now
from app.shared.idempotency import check_idempotency, save_idempotency

FORBIDDEN_IMPORT_COLUMNS = {
    "payment_status",
    "paid_amount",
    "verified_paid_paise",
    "payments",
    "sales",
    "sale_id",
    "sale_status",
    "ownership_info",
    "owner_count",
    "previous_owner_name",
}

SENSITIVE_IMPORT_FIELDS = {
    "selling_price_paise",
    "purchase_price_paise",
    "availability_status",
    "condition_type",
}

ALLOWED_IMPORT_STATUSES = {
    "draft",
    "pending_inspection",
    "under_preparation",
    "available",
    "reserved",
    "returned",
    "archived",
}


def _parse_inr_to_paise(val: Any) -> int:
    try:
        dec = Decimal(str(val).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Invalid numeric price") from exc
    if dec < 0:
        raise ValueError("Price cannot be negative")
    return int((dec * 100).to_integral_value())


def _parse_bool(val: Any) -> bool:
    s = str(val).strip().lower()
    if s in {"true", "1", "yes", "y"}:
        return True
    if s in {"false", "0", "no", "n"}:
        return False
    raise ValueError("Expected boolean (TRUE/FALSE)")


class InventoryAuditService:
    def __init__(self, db: Any) -> None:
        self.db = db
        self.vehicle_repo = VehicleRepository(db)
        self.audit = AuditService(db)

    # --- Audit Sessions & Per-Vehicle Audit Records ---

    async def create_session(
        self, ctx: TenantContext, payload: AuditSessionCreateRequest
    ) -> dict[str, Any]:
        now = utc_now()
        doc = {
            "business_id": to_object_id(ctx.business_id),
            "branch_id": to_object_id(payload.branch_id) if payload.branch_id else None,
            "title": payload.title.strip(),
            "status": "open",
            "total_checked": 0,
            "discrepancy_count": 0,
            "started_by": to_object_id(ctx.user_id),
            "completed_at": None,
            "notes": payload.notes,
            "created_at": now,
            "updated_at": now,
        }
        res = await self.db["audit_sessions"].insert_one(doc)
        doc["_id"] = res.inserted_id
        return serialize_doc(doc)  # type: ignore[return-value]

    async def list_sessions(self, ctx: TenantContext) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"business_id": to_object_id(ctx.business_id)}
        if ctx.allowed_branch_ids:
            query["branch_id"] = {"$in": [to_object_id(b) for b in ctx.allowed_branch_ids]}
        cursor = self.db["audit_sessions"].find(query).sort("created_at", -1)
        return [serialize_doc(d) for d in await cursor.to_list(length=100)]  # type: ignore[misc]

    async def record_vehicle_audit(
        self, ctx: TenantContext, session_id: str, payload: AuditRecordUpsertRequest
    ) -> dict[str, Any]:
        biz_oid = to_object_id(ctx.business_id)
        session_doc = await self.db["audit_sessions"].find_one(
            {"_id": to_object_id(session_id), "business_id": biz_oid}
        )
        if not session_doc:
            raise NotFoundError("Audit session not found")
        if session_doc["status"] != "open":
            raise AppError("Audit session is already closed")

        vehicle = await self.vehicle_repo.find_by_id(
            ctx.business_id, payload.vehicle_id, allowed_branch_ids=ctx.allowed_branch_ids or None
        )
        if not vehicle:
            raise NotFoundError("Vehicle not found")

        now = utc_now()
        record_doc = {
            "business_id": biz_oid,
            "branch_id": vehicle["branch_id"],
            "audit_session_id": session_doc["_id"],
            "vehicle_id": vehicle["_id"],
            "audit_status": payload.audit_status,
            "discrepancy_fields": payload.discrepancy_fields,
            "observed_odometer_km": payload.observed_odometer_km,
            "notes": payload.notes,
            "audited_by": to_object_id(ctx.user_id),
            "created_at": now,
        }
        res = await self.db["audit_records"].insert_one(record_doc)
        record_doc["_id"] = res.inserted_id

        all_records = await self.db["audit_records"].find(
            {"business_id": biz_oid, "audit_session_id": session_doc["_id"]}
        ).to_list(length=2000)
        disc_count = sum(1 for r in all_records if r["audit_status"] in {"discrepancy", "missing"})

        await self.db["audit_sessions"].update_one(
            {"_id": session_doc["_id"]},
            {
                "$set": {
                    "total_checked": len(all_records),
                    "discrepancy_count": disc_count,
                    "updated_at": now,
                }
            },
        )
        await self.db["audit_activity_logs"].insert_one(
            {
                "business_id": biz_oid,
                "branch_id": vehicle["branch_id"],
                "vehicle_id": vehicle["_id"],
                "actor_user_id": to_object_id(ctx.user_id),
                "actor_name": ctx.full_name,
                "action_type": "physical_audit_record",
                "previous_values": {"odometer_reading_km": vehicle.get("odometer_reading_km")},
                "updated_values": {
                    "audit_status": payload.audit_status,
                    "discrepancy_fields": payload.discrepancy_fields,
                    "observed_odometer_km": payload.observed_odometer_km,
                },
                "import_batch_id": None,
                "approval_status": "not_required",
                "reason": payload.notes or f"Audit session {session_doc['title']}",
                "created_at": now,
            }
        )
        return serialize_doc(record_doc)  # type: ignore[return-value]

    async def complete_session(self, ctx: TenantContext, session_id: str) -> dict[str, Any]:
        biz_oid = to_object_id(ctx.business_id)
        now = utc_now()
        updated = await self.db["audit_sessions"].find_one_and_update(
            {"_id": to_object_id(session_id), "business_id": biz_oid, "status": "open"},
            {"$set": {"status": "completed", "completed_at": now, "updated_at": now}},
            return_document=True,
        )
        if not updated:
            raise NotFoundError("Open audit session not found")
        return serialize_doc(updated)  # type: ignore[return-value]

    # --- Export & Templates ---

    async def export_inventory(self, ctx: TenantContext, file_format: str) -> bytes:
        biz_oid = to_object_id(ctx.business_id)
        query = self.vehicle_repo._scope_filter(
            ctx.business_id, allowed_branch_ids=ctx.allowed_branch_ids or None
        )
        vehicles = await self.db["vehicles"].find(query).sort("created_at", -1).to_list(length=5000)
        branches = await self.db["branches"].find({"business_id": biz_oid}).to_list(length=200)
        branches_by_id = {str(b["_id"]): b for b in branches}
        include_cost = "vehicles:read_cost" in ctx.permissions
        return build_inventory_export(
            vehicles, branches_by_id, include_cost=include_cost, file_format=file_format
        )

    @staticmethod
    def get_template(file_format: str) -> bytes:
        return build_import_template(file_format)

    # --- Bulk Import Preview & Safe Execution ---

    async def preview_import(
        self, ctx: TenantContext, *, filename: str, data: bytes
    ) -> dict[str, Any]:
        file_format, rows = parse_tabular_upload(data, filename)
        if not rows:
            raise AppError("Uploaded file contains no data rows")

        biz_oid = to_object_id(ctx.business_id)
        all_vehicles = await self.db["vehicles"].find({"business_id": biz_oid}).to_list(length=10000)
        by_id = {str(v["_id"]): v for v in all_vehicles}
        by_code = {v["vehicle_code"].upper(): v for v in all_vehicles}
        by_reg = {
            v["registration_number_norm"]: v
            for v in all_vehicles
            if v.get("registration_number_norm")
        }

        now = utc_now()
        batch_doc = {
            "business_id": biz_oid,
            "file_name": filename,
            "file_format": file_format,
            "status": "previewed",
            "total_rows": len(rows),
            "valid_rows_count": 0,
            "error_rows_count": 0,
            "sensitive_rows_count": 0,
            "applied_rows_count": 0,
            "preview_rows": [],
            "approval_request_id": None,
            "uploaded_by": to_object_id(ctx.user_id),
            "created_at": now,
            "updated_at": now,
        }
        batch_res = await self.db["import_batches"].insert_one(batch_doc)
        batch_oid = batch_res.inserted_id

        seen_vehicle_ids: set[str] = set()
        seen_regs: set[str] = set()
        preview_rows: list[dict[str, Any]] = []
        error_docs: list[dict[str, Any]] = []

        for row in rows:
            row_num = int(row["_row_number"])
            raw_vid = str(row.get("vehicle_id") or "").strip()
            raw_vcode = str(row.get("vehicle_code") or "").strip().upper()
            ident = raw_vid or raw_vcode or f"row-{row_num}"

            def add_err(code: str, msg: str) -> None:
                error_docs.append(
                    {
                        "business_id": biz_oid,
                        "import_batch_id": batch_oid,
                        "row_number": row_num,
                        "vehicle_identifier": ident,
                        "error_code": code,
                        "error_message": msg,
                        "created_at": now,
                    }
                )

            # Check forbidden columns anywhere with non-empty values
            forbidden_used = [c for c in FORBIDDEN_IMPORT_COLUMNS if row.get(c) not in (None, "")]
            if forbidden_used:
                add_err(
                    "forbidden_fields",
                    f"Bulk import cannot modify protected fields: {', '.join(sorted(forbidden_used))}",
                )
                continue

            if not raw_vid and not raw_vcode:
                add_err("missing_identifier", "Row must specify vehicle_id or vehicle_code")
                continue

            target = by_id.get(raw_vid) if raw_vid else by_code.get(raw_vcode)
            if not target:
                add_err("vehicle_not_found", f"No matching vehicle found in this business for '{ident}'")
                continue

            target_id_str = str(target["_id"])
            if ctx.allowed_branch_ids and str(target["branch_id"]) not in ctx.allowed_branch_ids:
                add_err("branch_forbidden", "You do not have branch access to modify this vehicle")
                continue

            if target["availability_status"] in {"sold", "delivered"}:
                add_err(
                    "locked_sale_vehicle",
                    f"Vehicle is '{target['availability_status']}' and cannot be modified via bulk import",
                )
                continue

            if target_id_str in seen_vehicle_ids:
                add_err("duplicate_vehicle_in_file", f"Duplicate vehicle '{target['vehicle_code']}' in import file")
                continue
            seen_vehicle_ids.add(target_id_str)

            # Parse candidate updates & validate fields
            old_vals: dict[str, Any] = {}
            new_vals: dict[str, Any] = {}
            row_invalid = False

            # Registration number duplicate check
            if row.get("registration_number") not in (None, ""):
                new_reg = str(row["registration_number"]).strip().upper()
                new_reg_norm = normalize_identifier(new_reg)
                if new_reg_norm:
                    if new_reg_norm in seen_regs:
                        add_err("duplicate_registration_in_file", f"Duplicate registration '{new_reg}' in file")
                        row_invalid = True
                    else:
                        existing_owner = by_reg.get(new_reg_norm)
                        if existing_owner and str(existing_owner["_id"]) != target_id_str:
                            add_err(
                                "duplicate_registration_db",
                                f"Registration '{new_reg}' already belongs to {existing_owner['vehicle_code']}",
                            )
                            row_invalid = True
                        else:
                            seen_regs.add(new_reg_norm)
                            if new_reg != (target.get("registration_number") or ""):
                                old_vals["registration_number"] = target.get("registration_number")
                                new_vals["registration_number"] = new_reg
                                new_vals["registration_number_norm"] = new_reg_norm
            if row_invalid:
                continue

            for str_field in ("colour", "variant", "description"):
                if row.get(str_field) not in (None, ""):
                    val = str(row[str_field]).strip()
                    if val != (target.get(str_field) or ""):
                        old_vals[str_field] = target.get(str_field)
                        new_vals[str_field] = val

            if row.get("odometer_reading_km") not in (None, ""):
                try:
                    odo = int(float(str(row["odometer_reading_km"])))
                    if odo < 0:
                        raise ValueError("negative")
                    if odo != target.get("odometer_reading_km", 0):
                        old_vals["odometer_reading_km"] = target.get("odometer_reading_km", 0)
                        new_vals["odometer_reading_km"] = odo
                except ValueError:
                    add_err("invalid_odometer", "odometer_reading_km must be a non-negative integer")
                    continue

            if row.get("public_catalogue_approved") not in (None, ""):
                try:
                    pub = _parse_bool(row["public_catalogue_approved"])
                    if pub != bool(target.get("public_catalogue_approved", False)):
                        old_vals["public_catalogue_approved"] = bool(target.get("public_catalogue_approved", False))
                        new_vals["public_catalogue_approved"] = pub
                except ValueError as exc:
                    add_err("invalid_boolean", str(exc))
                    continue

            if row.get("condition_type") not in (None, ""):
                cond = str(row["condition_type"]).strip().lower()
                if cond not in {"new", "used"}:
                    add_err("invalid_condition_type", "condition_type must be 'new' or 'used'")
                    continue
                if cond != target.get("condition_type"):
                    old_vals["condition_type"] = target.get("condition_type")
                    new_vals["condition_type"] = cond

            if row.get("availability_status") not in (None, ""):
                st = str(row["availability_status"]).strip().lower()
                if st not in ALLOWED_IMPORT_STATUSES:
                    add_err(
                        "invalid_status",
                        f"Status '{st}' is not allowed in bulk audit (allowed: {sorted(ALLOWED_IMPORT_STATUSES)})",
                    )
                    continue
                if st != target.get("availability_status"):
                    old_vals["availability_status"] = target.get("availability_status")
                    new_vals["availability_status"] = st

            if row.get("selling_price_inr") not in (None, ""):
                try:
                    sp = _parse_inr_to_paise(row["selling_price_inr"])
                    if sp != target.get("selling_price_paise"):
                        old_vals["selling_price_paise"] = target.get("selling_price_paise")
                        new_vals["selling_price_paise"] = sp
                except ValueError as exc:
                    add_err("invalid_selling_price", str(exc))
                    continue

            if row.get("purchase_price_inr") not in (None, ""):
                if "vehicles:read_cost" not in ctx.permissions:
                    add_err("cost_permission_denied", "Role is not authorized to modify purchase prices")
                    continue
                try:
                    pp = _parse_inr_to_paise(row["purchase_price_inr"])
                    if pp != target.get("purchase_price_paise"):
                        old_vals["purchase_price_paise"] = target.get("purchase_price_paise")
                        new_vals["purchase_price_paise"] = pp
                except ValueError as exc:
                    add_err("invalid_purchase_price", str(exc))
                    continue

            if not new_vals:
                continue

            changed_fields = [k for k in new_vals.keys() if not k.endswith("_norm")]
            sensitive_fields = [k for k in changed_fields if k in SENSITIVE_IMPORT_FIELDS]
            preview_rows.append(
                {
                    "row_number": row_num,
                    "vehicle_id": target_id_str,
                    "vehicle_code": target["vehicle_code"],
                    "old_values": old_vals,
                    "new_values": {k: v for k, v in new_vals.items() if not k.endswith("_norm")},
                    "_db_updates": new_vals,
                    "changed_fields": changed_fields,
                    "sensitive_fields": sensitive_fields,
                }
            )

        if error_docs:
            await self.db["import_errors"].insert_many(error_docs)

        sensitive_rows_count = sum(1 for r in preview_rows if r["sensitive_fields"])
        status_val = "failed" if (not preview_rows and error_docs) else "previewed"
        await self.db["import_batches"].update_one(
            {"_id": batch_oid},
            {
                "$set": {
                    "status": status_val,
                    "valid_rows_count": len(preview_rows),
                    "error_rows_count": len(error_docs),
                    "sensitive_rows_count": sensitive_rows_count,
                    "preview_rows": preview_rows,
                    "updated_at": utc_now(),
                }
            },
        )
        return await self.get_import_batch(ctx, str(batch_oid))

    async def get_import_batch(self, ctx: TenantContext, batch_id: str) -> dict[str, Any]:
        biz_oid = to_object_id(ctx.business_id)
        batch = await self.db["import_batches"].find_one(
            {"_id": to_object_id(batch_id), "business_id": biz_oid}
        )
        if not batch:
            raise NotFoundError("Import batch not found")

        errors = await self.db["import_errors"].find(
            {"business_id": biz_oid, "import_batch_id": batch["_id"]}
        ).sort("row_number", 1).to_list(length=1000)

        out = serialize_doc(batch) or {}
        for row in out.get("preview_rows", []):
            row.pop("_db_updates", None)
        out["errors"] = [serialize_doc(e) for e in errors]
        return out

    async def download_error_report(
        self, ctx: TenantContext, batch_id: str, file_format: str = "csv"
    ) -> bytes:
        batch = await self.get_import_batch(ctx, batch_id)
        return build_error_report(batch["errors"], file_format=file_format)

    async def confirm_import(
        self,
        ctx: TenantContext,
        batch_id: str,
        payload: ImportConfirmRequest,
        *,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        cached = await check_idempotency(
            self.db,
            business_id=ctx.business_id,
            endpoint=f"import_confirm:{batch_id}",
            key=idempotency_key,
            payload=payload.model_dump(),
        )
        if cached:
            return cached

        biz_oid = to_object_id(ctx.business_id)
        batch = await self.db["import_batches"].find_one(
            {"_id": to_object_id(batch_id), "business_id": biz_oid}
        )
        if not batch:
            raise NotFoundError("Import batch not found")
        if batch["status"] in {"applied", "partially_applied", "pending_approval"}:
            raise ConflictError(f"Import batch is already in '{batch['status']}' state")

        if batch["error_rows_count"] > 0 and not payload.allow_partial:
            raise AppError(
                "Import batch contains errors and allow_partial is false",
                code="import_has_errors",
            )

        now = utc_now()
        applied_count = 0
        sensitive_changes: list[dict[str, Any]] = []

        for row in batch.get("preview_rows", []):
            vehicle_oid = to_object_id(row["vehicle_id"])
            vehicle = await self.db["vehicles"].find_one(
                {"_id": vehicle_oid, "business_id": biz_oid}
            )
            if not vehicle or vehicle["availability_status"] in {"sold", "delivered"}:
                continue

            db_updates = dict(row.get("_db_updates", {}))
            non_sensitive_updates = {
                k: v for k, v in db_updates.items()
                if k not in SENSITIVE_IMPORT_FIELDS
            }
            sensitive_only_updates = {
                k: v for k, v in db_updates.items()
                if k in SENSITIVE_IMPORT_FIELDS
            }

            # Apply safe non-sensitive field updates immediately
            if non_sensitive_updates:
                non_sensitive_updates["updated_by"] = to_object_id(ctx.user_id)
                non_sensitive_updates["updated_at"] = now
                non_sensitive_updates["version"] = vehicle["version"] + 1
                await self.db["vehicles"].update_one(
                    {"_id": vehicle_oid, "business_id": biz_oid},
                    {"$set": non_sensitive_updates},
                )
                applied_count += 1
                await self.db["audit_activity_logs"].insert_one(
                    {
                        "business_id": biz_oid,
                        "branch_id": vehicle["branch_id"],
                        "vehicle_id": vehicle_oid,
                        "actor_user_id": to_object_id(ctx.user_id),
                        "actor_name": ctx.full_name,
                        "action_type": "bulk_import_update",
                        "previous_values": {
                            k: row["old_values"].get(k)
                            for k in row["old_values"]
                            if k not in SENSITIVE_IMPORT_FIELDS
                        },
                        "updated_values": {
                            k: row["new_values"].get(k)
                            for k in row["new_values"]
                            if k not in SENSITIVE_IMPORT_FIELDS
                        },
                        "import_batch_id": batch["_id"],
                        "approval_status": "not_required",
                        "reason": payload.reason,
                        "created_at": now,
                    }
                )

            # Sensitive changes ALWAYS require authorized approval (never silently applied)
            if sensitive_only_updates:
                sensitive_changes.append(
                    {
                        "vehicle_id": row["vehicle_id"],
                        "vehicle_code": row["vehicle_code"],
                        "branch_id": str(vehicle["branch_id"]),
                        "old_values": {
                            k: row["old_values"].get(k)
                            for k in sensitive_only_updates
                        },
                        "new_values": sensitive_only_updates,
                    }
                )

        approval_request_id = None
        if sensitive_changes:
            app_req = {
                "business_id": biz_oid,
                "request_type": "bulk_import_sensitive_changes",
                "import_batch_id": batch["_id"],
                "status": "pending",
                "requested_by": to_object_id(ctx.user_id),
                "requested_by_name": ctx.full_name,
                "reason": payload.reason,
                "changes": sensitive_changes,
                "reviewed_by": None,
                "reviewed_at": None,
                "review_notes": None,
                "created_at": now,
            }
            app_res = await self.db["approval_requests"].insert_one(app_req)
            approval_request_id = app_res.inserted_id

        final_status = (
            "pending_approval"
            if sensitive_changes
            else ("partially_applied" if batch["error_rows_count"] > 0 else "applied")
        )
        await self.db["import_batches"].update_one(
            {"_id": batch["_id"]},
            {
                "$set": {
                    "status": final_status,
                    "applied_rows_count": applied_count,
                    "approval_request_id": approval_request_id,
                    "updated_at": now,
                }
            },
        )
        await self.audit.log_event(
            business_id=ctx.business_id,
            actor_user_id=ctx.user_id,
            actor_role_key=ctx.role_key,
            action="inventory.bulk_import_confirmed",
            entity_type="import_batch",
            entity_id=batch_id,
            after_summary={
                "status": final_status,
                "applied_rows_count": applied_count,
                "pending_sensitive_count": len(sensitive_changes),
            },
        )
        result = await self.get_import_batch(ctx, batch_id)
        await save_idempotency(
            self.db,
            business_id=ctx.business_id,
            user_id=ctx.user_id,
            endpoint=f"import_confirm:{batch_id}",
            key=idempotency_key,
            payload=payload.model_dump(),
            status_code=200,
            response_body=result,
        )
        return result

    # --- Approvals & Activity History ---

    async def list_approvals(
        self, ctx: TenantContext, status_filter: str | None = None
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"business_id": to_object_id(ctx.business_id)}
        if status_filter:
            query["status"] = status_filter
        cursor = self.db["approval_requests"].find(query).sort("created_at", -1)
        return [serialize_doc(d) for d in await cursor.to_list(length=200)]  # type: ignore[misc]

    async def review_approval(
        self, ctx: TenantContext, request_id: str, payload: ApprovalReviewRequest
    ) -> dict[str, Any]:
        biz_oid = to_object_id(ctx.business_id)
        req_doc = await self.db["approval_requests"].find_one(
            {"_id": to_object_id(request_id), "business_id": biz_oid}
        )
        if not req_doc:
            raise NotFoundError("Approval request not found")
        if req_doc["status"] != "pending":
            raise ConflictError("Approval request has already been reviewed")

        now = utc_now()
        if payload.decision == "approved":
            for ch in req_doc.get("changes", []):
                v_oid = to_object_id(ch["vehicle_id"])
                vehicle = await self.db["vehicles"].find_one(
                    {"_id": v_oid, "business_id": biz_oid}
                )
                if not vehicle or vehicle["availability_status"] in {"sold", "delivered"}:
                    continue
                new_vals = dict(ch["new_values"])
                old_status = vehicle["availability_status"]
                new_vals["updated_by"] = to_object_id(ctx.user_id)
                new_vals["updated_at"] = now
                new_vals["version"] = vehicle["version"] + 1
                await self.db["vehicles"].update_one(
                    {"_id": v_oid, "business_id": biz_oid},
                    {"$set": new_vals},
                )
                if "availability_status" in new_vals and new_vals["availability_status"] != old_status:
                    await self.db["inventory_history"].insert_one(
                        {
                            "business_id": biz_oid,
                            "branch_id": vehicle["branch_id"],
                            "vehicle_id": v_oid,
                            "from_status": old_status,
                            "to_status": new_vals["availability_status"],
                            "reason": payload.review_notes or req_doc["reason"],
                            "reference_type": "bulk_import_approval",
                            "reference_id": str(req_doc.get("import_batch_id")),
                            "actor_user_id": to_object_id(ctx.user_id),
                            "created_at": now,
                        }
                    )
                await self.db["audit_activity_logs"].insert_one(
                    {
                        "business_id": biz_oid,
                        "branch_id": vehicle["branch_id"],
                        "vehicle_id": v_oid,
                        "actor_user_id": to_object_id(ctx.user_id),
                        "actor_name": ctx.full_name,
                        "action_type": "bulk_import_sensitive_approved",
                        "previous_values": ch["old_values"],
                        "updated_values": ch["new_values"],
                        "import_batch_id": req_doc.get("import_batch_id"),
                        "approval_status": "approved",
                        "reason": payload.review_notes or req_doc["reason"],
                        "created_at": now,
                    }
                )
        else:
            for ch in req_doc.get("changes", []):
                await self.db["audit_activity_logs"].insert_one(
                    {
                        "business_id": biz_oid,
                        "branch_id": to_object_id(ch["branch_id"]),
                        "vehicle_id": to_object_id(ch["vehicle_id"]),
                        "actor_user_id": to_object_id(ctx.user_id),
                        "actor_name": ctx.full_name,
                        "action_type": "bulk_import_sensitive_rejected",
                        "previous_values": ch["old_values"],
                        "updated_values": {},
                        "import_batch_id": req_doc.get("import_batch_id"),
                        "approval_status": "rejected",
                        "reason": payload.review_notes or "Sensitive change rejected",
                        "created_at": now,
                    }
                )

        updated = await self.db["approval_requests"].find_one_and_update(
            {"_id": req_doc["_id"]},
            {
                "$set": {
                    "status": payload.decision,
                    "reviewed_by": to_object_id(ctx.user_id),
                    "reviewed_at": now,
                    "review_notes": payload.review_notes,
                }
            },
            return_document=True,
        )
        if req_doc.get("import_batch_id"):
            await self.db["import_batches"].update_one(
                {"_id": req_doc["import_batch_id"]},
                {
                    "$set": {
                        "status": "applied" if payload.decision == "approved" else "partially_applied",
                        "updated_at": now,
                    }
                },
            )
        return serialize_doc(updated)  # type: ignore[return-value]

    async def list_activity_logs(
        self, ctx: TenantContext, vehicle_id: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"business_id": to_object_id(ctx.business_id)}
        if ctx.allowed_branch_ids:
            query["branch_id"] = {"$in": [to_object_id(b) for b in ctx.allowed_branch_ids]}
        if vehicle_id:
            query["vehicle_id"] = to_object_id(vehicle_id)
        cursor = self.db["audit_activity_logs"].find(query).sort("created_at", -1).limit(limit)
        return [serialize_doc(d) for d in await cursor.to_list(length=limit)]  # type: ignore[misc]

    # --- Audit Dashboard ---

    async def get_dashboard(self, ctx: TenantContext) -> dict[str, Any]:
        biz_oid = to_object_id(ctx.business_id)
        branch_filter: dict[str, Any] = {}
        if ctx.allowed_branch_ids:
            branch_filter = {"branch_id": {"$in": [to_object_id(b) for b in ctx.allowed_branch_ids]}}

        inspections = await self.db["inspections"].find({"business_id": biz_oid, **branch_filter}).to_list(length=5000)
        audit_records = await self.db["audit_records"].find({"business_id": biz_oid, **branch_filter}).to_list(length=5000)
        vehicles = await self.db["vehicles"].find({"business_id": biz_oid, **branch_filter}).to_list(length=5000)
        branches = await self.db["branches"].find({"business_id": biz_oid}).to_list(length=200)

        audited_vehicle_ids = {str(r["vehicle_id"]) for r in audit_records} | {
            str(i["vehicle_id"]) for i in inspections if i["approval_status"] == "approved"
        }
        pending_inspections = sum(
            1 for i in inspections if i["approval_status"] in {"pending", "in_progress", "submitted", "revision_requested"}
        )
        completed_inspections = sum(1 for i in inspections if i["approval_status"] == "approved")

        discrepancy_vehicle_ids = {
            str(r["vehicle_id"]) for r in audit_records if r["audit_status"] in {"discrepancy", "missing"}
        } | {
            str(i["vehicle_id"]) for i in inspections if i.get("discrepancy_count", 0) > 0
        }

        failed_imports = await self.db["import_batches"].count_documents(
            {"business_id": biz_oid, "status": "failed"}
        )
        pending_approvals = await self.db["approval_requests"].count_documents(
            {"business_id": biz_oid, "status": "pending"}
        )

        last_dates = [r["created_at"] for r in audit_records] + [
            i["updated_at"] for i in inspections if i["approval_status"] == "approved"
        ]
        last_audit_date = max(last_dates) if last_dates else None

        branch_perf: list[dict[str, Any]] = []
        for b in branches:
            bid_str = str(b["_id"])
            if ctx.allowed_branch_ids and bid_str not in ctx.allowed_branch_ids:
                continue
            b_vehicles = [v for v in vehicles if str(v["branch_id"]) == bid_str]
            b_insps = [i for i in inspections if str(i["branch_id"]) == bid_str]
            b_recs = [r for r in audit_records if str(r["branch_id"]) == bid_str]
            b_audited = {str(r["vehicle_id"]) for r in b_recs} | {
                str(i["vehicle_id"]) for i in b_insps if i["approval_status"] == "approved"
            }
            b_disc = {
                str(r["vehicle_id"]) for r in b_recs if r["audit_status"] in {"discrepancy", "missing"}
            } | {
                str(i["vehicle_id"]) for i in b_insps if i.get("discrepancy_count", 0) > 0
            }
            branch_perf.append(
                {
                    "branch_id": bid_str,
                    "branch_name": b["name"],
                    "branch_code": b["code"],
                    "total_vehicles": len(b_vehicles),
                    "audited_vehicles": len(b_audited),
                    "pending_inspections": sum(
                        1 for i in b_insps if i["approval_status"] in {"pending", "in_progress", "submitted", "revision_requested"}
                    ),
                    "completed_inspections": sum(1 for i in b_insps if i["approval_status"] == "approved"),
                    "discrepancies": len(b_disc),
                }
            )

        return {
            "total_vehicles_audited": len(audited_vehicle_ids),
            "pending_inspections": pending_inspections,
            "completed_inspections": completed_inspections,
            "vehicles_with_discrepancies": len(discrepancy_vehicle_ids),
            "failed_imports": failed_imports,
            "pending_approvals": pending_approvals,
            "last_audit_date": last_audit_date,
            "branch_performance": branch_perf,
        }
