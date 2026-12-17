from typing import Any

from app.core.dependencies import TenantContext
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.modules.audit.service import AuditService
from app.modules.payments.schemas import PaymentCreateRequest, PaymentVerifyRequest
from app.shared.bson_types import serialize_doc, to_object_id, utc_now
from app.shared.idempotency import check_idempotency, save_idempotency
from app.shared.pdf_generator import generate_payment_receipt_pdf


class PaymentService:
    def __init__(self, db: Any) -> None:
        self.db = db
        self.audit = AuditService(db)

    async def record_payment(
        self,
        ctx: TenantContext,
        payload: PaymentCreateRequest,
        *,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        cached = await check_idempotency(
            self.db,
            business_id=ctx.business_id,
            endpoint="payments:create",
            key=idempotency_key,
            payload=payload.model_dump(),
        )
        if cached:
            return cached

        biz_oid = to_object_id(ctx.business_id)
        sale = await self.db["sales"].find_one(
            {"_id": to_object_id(payload.sale_id), "business_id": biz_oid}
        )
        if not sale:
            raise NotFoundError("Sale not found")

        if payload.payment_type != "refund" and sale["sale_status"] in {"cancelled", "returned"}:
            raise AppError("Cannot record non-refund payment on a cancelled or returned sale")

        count = await self.db["payments"].count_documents({"business_id": biz_oid})
        now = utc_now()
        doc = {
            "business_id": biz_oid,
            "branch_id": sale["branch_id"],
            "sale_id": sale["_id"],
            "customer_id": sale["customer_id"],
            "receipt_number": f"RCP-{count + 1:06d}",
            "payment_method": payload.payment_method,
            "payment_type": payload.payment_type,
            "amount_paise": payload.amount_paise,
            "transaction_reference": payload.transaction_reference.strip()
            if payload.transaction_reference
            else None,
            "payment_date": payload.payment_date or now.date().isoformat(),
            "recorded_by": to_object_id(ctx.user_id),
            "verification_status": "pending",
            "verified_by": None,
            "verified_at": None,
            "notes": payload.notes,
            "created_at": now,
            "updated_at": now,
        }
        res = await self.db["payments"].insert_one(doc)
        doc["_id"] = res.inserted_id

        await self.audit.log_event(
            business_id=ctx.business_id,
            branch_id=str(sale["branch_id"]),
            actor_user_id=ctx.user_id,
            actor_role_key=ctx.role_key,
            action="payment.recorded",
            entity_type="payment",
            entity_id=str(doc["_id"]),
            after_summary={
                "receipt_number": doc["receipt_number"],
                "amount_paise": payload.amount_paise,
                "method": payload.payment_method,
            },
        )
        out = serialize_doc(doc) or {}
        await save_idempotency(
            self.db,
            business_id=ctx.business_id,
            user_id=ctx.user_id,
            endpoint="payments:create",
            key=idempotency_key,
            payload=payload.model_dump(),
            status_code=201,
            response_body=out,
        )
        return out

    async def list_payments(
        self, ctx: TenantContext, sale_id: str | None = None, verification_status: str | None = None
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"business_id": to_object_id(ctx.business_id)}
        if ctx.allowed_branch_ids:
            query["branch_id"] = {"$in": [to_object_id(b) for b in ctx.allowed_branch_ids]}
        if sale_id:
            query["sale_id"] = to_object_id(sale_id)
        if verification_status:
            query["verification_status"] = verification_status
        cursor = self.db["payments"].find(query).sort("created_at", -1).limit(300)
        return [serialize_doc(d) for d in await cursor.to_list(length=300)]  # type: ignore[misc]

    async def verify_payment(
        self, ctx: TenantContext, payment_id: str, payload: PaymentVerifyRequest
    ) -> dict[str, Any]:
        biz_oid = to_object_id(ctx.business_id)
        payment = await self.db["payments"].find_one(
            {"_id": to_object_id(payment_id), "business_id": biz_oid}
        )
        if not payment:
            raise NotFoundError("Payment not found")

        current_ver = payment["verification_status"]
        if payload.decision in {"verified", "rejected"} and current_ver != "pending":
            raise ConflictError(f"Payment is already '{current_ver}'")
        if payload.decision == "reversed" and current_ver != "verified":
            raise AppError("Only verified payments can be reversed")

        now = utc_now()
        updated_payment = await self.db["payments"].find_one_and_update(
            {"_id": payment["_id"], "business_id": biz_oid, "verification_status": current_ver},
            {
                "$set": {
                    "verification_status": payload.decision,
                    "verified_by": to_object_id(ctx.user_id),
                    "verified_at": now,
                    "notes": payload.notes or payment.get("notes"),
                    "updated_at": now,
                }
            },
            return_document=True,
        )
        if not updated_payment:
            raise ConflictError("Concurrent payment verification detected")

        # Reconcile sale totals strictly from verified payments
        await self._reconcile_sale(biz_oid, payment["sale_id"], now)

        await self.audit.log_event(
            business_id=ctx.business_id,
            branch_id=str(payment["branch_id"]),
            actor_user_id=ctx.user_id,
            actor_role_key=ctx.role_key,
            action=f"payment.{payload.decision}",
            entity_type="payment",
            entity_id=payment_id,
            after_summary={"amount_paise": payment["amount_paise"], "sale_id": str(payment["sale_id"])},
        )
        return serialize_doc(updated_payment)  # type: ignore[return-value]

    async def _reconcile_sale(self, biz_oid: Any, sale_oid: Any, now: Any) -> None:
        sale = await self.db["sales"].find_one({"_id": sale_oid, "business_id": biz_oid})
        if not sale:
            return
        verified_payments = await self.db["payments"].find(
            {
                "business_id": biz_oid,
                "sale_id": sale_oid,
                "verification_status": "verified",
            }
        ).to_list(length=500)

        collected = sum(
            p["amount_paise"] for p in verified_payments if p.get("payment_type") != "refund"
        )
        refunded = sum(
            p["amount_paise"] for p in verified_payments if p.get("payment_type") == "refund"
        )
        net_paid = max(0, collected - refunded)
        selling_price = sale["negotiated_selling_price_paise"]
        pending = max(0, selling_price - net_paid)

        if sale["sale_status"] in {"cancelled", "returned"}:
            if refunded > 0 and net_paid == 0:
                pay_status = "refunded"
            elif refunded > 0:
                pay_status = "partially_refunded"
            elif net_paid > 0:
                pay_status = "refund_pending"
            else:
                pay_status = "unpaid"
        else:
            if net_paid >= selling_price:
                pay_status = "paid"
            elif net_paid > 0:
                pay_status = "partially_paid"
            else:
                pay_status = "unpaid"

        await self.db["sales"].update_one(
            {"_id": sale_oid, "business_id": biz_oid},
            {
                "$set": {
                    "verified_paid_paise": net_paid,
                    "pending_amount_paise": pending,
                    "payment_status": pay_status,
                    "updated_at": now,
                }
            },
        )

    async def get_receipt_pdf(self, ctx: TenantContext, payment_id: str) -> bytes:
        biz_oid = to_object_id(ctx.business_id)
        payment = await self.db["payments"].find_one(
            {"_id": to_object_id(payment_id), "business_id": biz_oid}
        )
        if not payment:
            raise NotFoundError("Payment not found")
        business = await self.db["businesses"].find_one({"_id": biz_oid}) or {}
        customer = await self.db["customers"].find_one({"_id": payment["customer_id"]}) or {}
        sale = await self.db["sales"].find_one({"_id": payment["sale_id"]}) or {}
        return generate_payment_receipt_pdf(
            business=business, customer=customer, sale=sale, payment=payment
        )
