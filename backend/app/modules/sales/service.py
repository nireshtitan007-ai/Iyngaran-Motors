from typing import Any

from app.core.dependencies import TenantContext
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.modules.audit.service import AuditService
from app.modules.sales.schemas import (
    QuotationCreateRequest,
    SaleCancelRequest,
    SaleCreateRequest,
    SaleDeliverRequest,
)
from app.shared.bson_types import serialize_doc, to_object_id, utc_now
from app.shared.idempotency import check_idempotency, save_idempotency
from app.shared.pdf_generator import generate_quotation_pdf, generate_sale_bill_pdf


class SalesService:
    def __init__(self, db: Any) -> None:
        self.db = db
        self.audit = AuditService(db)

    @staticmethod
    def mask_profit_if_unauthorized(doc: dict[str, Any], ctx: TenantContext) -> dict[str, Any]:
        if "sales:read_profit" not in ctx.permissions:
            doc["cost_snapshot"] = None
            doc["gross_profit_paise"] = None
        return doc

    # --- Quotations ---

    async def create_quotation(
        self, ctx: TenantContext, payload: QuotationCreateRequest
    ) -> dict[str, Any]:
        biz_oid = to_object_id(ctx.business_id)
        customer = await self.db["customers"].find_one(
            {"_id": to_object_id(payload.customer_id), "business_id": biz_oid}
        )
        if not customer:
            raise NotFoundError("Customer not found")

        vehicle = await self.db["vehicles"].find_one(
            {"_id": to_object_id(payload.vehicle_id), "business_id": biz_oid}
        )
        if not vehicle:
            raise NotFoundError("Vehicle not found")

        charges_total = sum(c.amount_paise for c in payload.additional_charges)
        total_quote = max(0, payload.quoted_price_paise - payload.discount_paise + charges_total)
        count = await self.db["quotations"].count_documents({"business_id": biz_oid})
        now = utc_now()

        doc = {
            "business_id": biz_oid,
            "branch_id": vehicle["branch_id"],
            "quote_number": f"QT-{count + 1:06d}",
            "customer_id": customer["_id"],
            "lead_id": to_object_id(payload.lead_id) if payload.lead_id else None,
            "vehicle_id": vehicle["_id"],
            "listed_price_paise": vehicle["selling_price_paise"],
            "quoted_price_paise": payload.quoted_price_paise,
            "discount_paise": payload.discount_paise,
            "additional_charges": [c.model_dump() for c in payload.additional_charges],
            "total_quote_paise": total_quote,
            "valid_until": payload.valid_until,
            "status": "sent",
            "salesperson_id": to_object_id(ctx.user_id),
            "notes": payload.notes,
            "created_by": to_object_id(ctx.user_id),
            "created_at": now,
            "updated_at": now,
        }
        res = await self.db["quotations"].insert_one(doc)
        doc["_id"] = res.inserted_id
        return serialize_doc(doc)  # type: ignore[return-value]

    async def list_quotations(self, ctx: TenantContext) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"business_id": to_object_id(ctx.business_id)}
        if ctx.allowed_branch_ids:
            query["branch_id"] = {"$in": [to_object_id(b) for b in ctx.allowed_branch_ids]}
        cursor = self.db["quotations"].find(query).sort("created_at", -1).limit(200)
        return [serialize_doc(d) for d in await cursor.to_list(length=200)]  # type: ignore[misc]

    async def get_quotation_pdf(self, ctx: TenantContext, quotation_id: str) -> bytes:
        biz_oid = to_object_id(ctx.business_id)
        q = await self.db["quotations"].find_one(
            {"_id": to_object_id(quotation_id), "business_id": biz_oid}
        )
        if not q:
            raise NotFoundError("Quotation not found")
        business = await self.db["businesses"].find_one({"_id": biz_oid}) or {}
        branch = await self.db["branches"].find_one({"_id": q["branch_id"]}) or {}
        customer = await self.db["customers"].find_one({"_id": q["customer_id"]}) or {}
        vehicle = await self.db["vehicles"].find_one({"_id": q["vehicle_id"]}) or {}
        return generate_quotation_pdf(
            business=business, branch=branch, customer=customer, vehicle=vehicle, quotation=q
        )

    # --- Sales (with Atomic Double-Sale Prevention) ---

    async def create_sale(
        self,
        ctx: TenantContext,
        payload: SaleCreateRequest,
        *,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        cached = await check_idempotency(
            self.db,
            business_id=ctx.business_id,
            endpoint="sales:create",
            key=idempotency_key,
            payload=payload.model_dump(),
        )
        if cached:
            return self.mask_profit_if_unauthorized(dict(cached), ctx)

        biz_oid = to_object_id(ctx.business_id)
        customer = await self.db["customers"].find_one(
            {"_id": to_object_id(payload.customer_id), "business_id": biz_oid}
        )
        if not customer:
            raise NotFoundError("Customer not found")

        vehicle_oid = to_object_id(payload.vehicle_id)
        target_vehicle_status = "reserved" if payload.sale_status == "booked" else "sold"
        now = utc_now()

        # Atomic conditional vehicle lock: prevents two concurrent requests from selling the same vehicle
        locked_vehicle = await self.db["vehicles"].find_one_and_update(
            {
                "_id": vehicle_oid,
                "business_id": biz_oid,
                "availability_status": {"$in": ["available", "reserved"]},
            },
            {
                "$set": {
                    "availability_status": target_vehicle_status,
                    "updated_by": to_object_id(ctx.user_id),
                    "updated_at": now,
                }
            },
            return_document=False,  # Returns pre-update doc for accurate from_status & costs
        )
        if not locked_vehicle:
            raise ConflictError(
                "Vehicle is not available for sale (already sold, reserved, or missing)",
                code="vehicle_unavailable_for_sale",
            )

        # Ensure no active sale already exists in sales collection
        existing_active_sale = await self.db["sales"].find_one(
            {
                "business_id": biz_oid,
                "vehicle_id": vehicle_oid,
                "sale_status": {"$in": ["booked", "confirmed", "delivered"]},
            }
        )
        if existing_active_sale:
            # Roll back vehicle status if somehow active sale existed
            await self.db["vehicles"].update_one(
                {"_id": vehicle_oid, "business_id": biz_oid},
                {"$set": {"availability_status": locked_vehicle["availability_status"]}},
            )
            raise ConflictError("Vehicle already has an active sale", code="duplicate_active_sale")

        purchase_paise = int(locked_vehicle.get("purchase_price_paise", 0))
        refurb_paise = int(locked_vehicle.get("refurbishment_cost_paise", 0))
        other_paise = int(locked_vehicle.get("other_expense_paise", 0))
        total_cost = purchase_paise + refurb_paise + other_paise
        gross_profit = payload.negotiated_selling_price_paise - total_cost
        commission_paise = (payload.negotiated_selling_price_paise * payload.commission_rate_bps) // 10000

        count = await self.db["sales"].count_documents({"business_id": biz_oid})
        sale_doc = {
            "business_id": biz_oid,
            "branch_id": locked_vehicle["branch_id"],
            "sale_number": f"SL-{count + 1:06d}",
            "customer_id": customer["_id"],
            "vehicle_id": vehicle_oid,
            "lead_id": to_object_id(payload.lead_id) if payload.lead_id else None,
            "quotation_id": to_object_id(payload.quotation_id) if payload.quotation_id else None,
            "salesperson_id": to_object_id(payload.salesperson_id or ctx.user_id),
            "listed_price_paise": locked_vehicle["selling_price_paise"],
            "negotiated_selling_price_paise": payload.negotiated_selling_price_paise,
            "booking_amount_paise": payload.booking_amount_paise,
            "verified_paid_paise": 0,
            "pending_amount_paise": payload.negotiated_selling_price_paise,
            "payment_status": "unpaid",
            "sale_status": payload.sale_status,
            "cost_snapshot": {
                "purchase_price_paise": purchase_paise,
                "refurbishment_cost_paise": refurb_paise,
                "other_expense_paise": other_paise,
                "total_cost_paise": total_cost,
            },
            "gross_profit_paise": gross_profit,
            "commission_paise": commission_paise,
            "gst_invoice_compliant": False,
            "delivery_record": None,
            "cancellation_record": None,
            "notes": payload.notes,
            "created_by": to_object_id(ctx.user_id),
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        res = await self.db["sales"].insert_one(sale_doc)
        sale_doc["_id"] = res.inserted_id

        await self.db["inventory_history"].insert_one(
            {
                "business_id": biz_oid,
                "branch_id": locked_vehicle["branch_id"],
                "vehicle_id": vehicle_oid,
                "from_status": locked_vehicle["availability_status"],
                "to_status": target_vehicle_status,
                "reason": f"Sale {sale_doc['sale_number']} ({payload.sale_status})",
                "reference_type": "sale",
                "reference_id": str(sale_doc["_id"]),
                "actor_user_id": to_object_id(ctx.user_id),
                "created_at": now,
            }
        )
        if payload.lead_id:
            await self.db["leads"].update_one(
                {"_id": to_object_id(payload.lead_id), "business_id": biz_oid},
                {
                    "$set": {
                        "lead_status": "booking" if payload.sale_status == "booked" else "converted",
                        "updated_at": now,
                    }
                },
            )

        await self.audit.log_event(
            business_id=ctx.business_id,
            branch_id=str(locked_vehicle["branch_id"]),
            actor_user_id=ctx.user_id,
            actor_role_key=ctx.role_key,
            action="sale.created",
            entity_type="sale",
            entity_id=str(sale_doc["_id"]),
            after_summary={"sale_number": sale_doc["sale_number"], "vehicle_id": payload.vehicle_id},
        )

        out = serialize_doc(sale_doc) or {}
        out["customer_name"] = customer["name"]
        out["vehicle_code"] = locked_vehicle["vehicle_code"]
        await save_idempotency(
            self.db,
            business_id=ctx.business_id,
            user_id=ctx.user_id,
            endpoint="sales:create",
            key=idempotency_key,
            payload=payload.model_dump(),
            status_code=201,
            response_body=out,
        )
        return self.mask_profit_if_unauthorized(dict(out), ctx)

    async def list_sales(self, ctx: TenantContext) -> list[dict[str, Any]]:
        biz_oid = to_object_id(ctx.business_id)
        query: dict[str, Any] = {"business_id": biz_oid}
        if ctx.allowed_branch_ids:
            query["branch_id"] = {"$in": [to_object_id(b) for b in ctx.allowed_branch_ids]}
        sales = await self.db["sales"].find(query).sort("created_at", -1).to_list(length=300)

        cust_ids = list({s["customer_id"] for s in sales})
        veh_ids = list({s["vehicle_id"] for s in sales})
        custs = {str(c["_id"]): c for c in (await self.db["customers"].find({"_id": {"$in": cust_ids}}).to_list(length=len(cust_ids)) if cust_ids else [])}
        vehs = {str(v["_id"]): v for v in (await self.db["vehicles"].find({"_id": {"$in": veh_ids}}).to_list(length=len(veh_ids)) if veh_ids else [])}

        out: list[dict[str, Any]] = []
        for s in sales:
            d = serialize_doc(s) or {}
            d["customer_name"] = custs.get(str(s["customer_id"]), {}).get("name")
            d["vehicle_code"] = vehs.get(str(s["vehicle_id"]), {}).get("vehicle_code")
            out.append(self.mask_profit_if_unauthorized(d, ctx))
        return out

    async def deliver_sale(
        self, ctx: TenantContext, sale_id: str, payload: SaleDeliverRequest
    ) -> dict[str, Any]:
        biz_oid = to_object_id(ctx.business_id)
        sale = await self.db["sales"].find_one({"_id": to_object_id(sale_id), "business_id": biz_oid})
        if not sale:
            raise NotFoundError("Sale not found")
        if sale["sale_status"] not in {"booked", "confirmed"}:
            raise AppError(f"Cannot deliver sale from '{sale['sale_status']}' status")

        now = utc_now()
        delivery = {
            "delivered_at": now.isoformat(),
            "delivered_by": ctx.user_id,
            "odometer_at_delivery_km": payload.odometer_at_delivery_km,
            "receiver_name": payload.receiver_name.strip(),
            "notes": payload.notes,
        }
        updated = await self.db["sales"].find_one_and_update(
            {"_id": sale["_id"], "business_id": biz_oid},
            {"$set": {"sale_status": "delivered", "delivery_record": delivery, "updated_at": now}},
            return_document=True,
        )
        await self.db["vehicles"].update_one(
            {"_id": sale["vehicle_id"], "business_id": biz_oid},
            {
                "$set": {
                    "availability_status": "delivered",
                    "odometer_reading_km": payload.odometer_at_delivery_km,
                    "updated_at": now,
                }
            },
        )
        await self.db["inventory_history"].insert_one(
            {
                "business_id": biz_oid,
                "branch_id": sale["branch_id"],
                "vehicle_id": sale["vehicle_id"],
                "from_status": "sold",
                "to_status": "delivered",
                "reason": f"Delivered to {payload.receiver_name}",
                "reference_type": "sale",
                "reference_id": sale_id,
                "actor_user_id": to_object_id(ctx.user_id),
                "created_at": now,
            }
        )
        return self.mask_profit_if_unauthorized(serialize_doc(updated) or {}, ctx)

    async def cancel_sale(
        self, ctx: TenantContext, sale_id: str, payload: SaleCancelRequest
    ) -> dict[str, Any]:
        biz_oid = to_object_id(ctx.business_id)
        sale = await self.db["sales"].find_one({"_id": to_object_id(sale_id), "business_id": biz_oid})
        if not sale:
            raise NotFoundError("Sale not found")
        if sale["sale_status"] in {"cancelled", "returned"}:
            raise ConflictError("Sale is already cancelled or returned")

        now = utc_now()
        new_sale_status = "returned" if payload.is_return else "cancelled"
        new_vehicle_status = "returned" if payload.is_return else "available"
        new_payment_status = (
            "refund_pending" if sale.get("verified_paid_paise", 0) > 0 else sale["payment_status"]
        )

        updated = await self.db["sales"].find_one_and_update(
            {"_id": sale["_id"], "business_id": biz_oid},
            {
                "$set": {
                    "sale_status": new_sale_status,
                    "payment_status": new_payment_status,
                    "cancellation_record": {
                        "cancelled_at": now.isoformat(),
                        "cancelled_by": ctx.user_id,
                        "reason": payload.reason,
                        "is_return": payload.is_return,
                    },
                    "updated_at": now,
                }
            },
            return_document=True,
        )
        await self.db["vehicles"].update_one(
            {"_id": sale["vehicle_id"], "business_id": biz_oid},
            {"$set": {"availability_status": new_vehicle_status, "updated_at": now}},
        )
        await self.db["inventory_history"].insert_one(
            {
                "business_id": biz_oid,
                "branch_id": sale["branch_id"],
                "vehicle_id": sale["vehicle_id"],
                "from_status": "sold",
                "to_status": new_vehicle_status,
                "reason": payload.reason,
                "reference_type": "cancellation",
                "reference_id": sale_id,
                "actor_user_id": to_object_id(ctx.user_id),
                "created_at": now,
            }
        )
        return self.mask_profit_if_unauthorized(serialize_doc(updated) or {}, ctx)

    async def get_sale_bill_pdf(self, ctx: TenantContext, sale_id: str) -> bytes:
        biz_oid = to_object_id(ctx.business_id)
        sale = await self.db["sales"].find_one({"_id": to_object_id(sale_id), "business_id": biz_oid})
        if not sale:
            raise NotFoundError("Sale not found")
        business = await self.db["businesses"].find_one({"_id": biz_oid}) or {}
        branch = await self.db["branches"].find_one({"_id": sale["branch_id"]}) or {}
        customer = await self.db["customers"].find_one({"_id": sale["customer_id"]}) or {}
        vehicle = await self.db["vehicles"].find_one({"_id": sale["vehicle_id"]}) or {}
        return generate_sale_bill_pdf(
            business=business, branch=branch, customer=customer, vehicle=vehicle, sale=sale
        )
