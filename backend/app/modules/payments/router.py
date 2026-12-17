from fastapi import APIRouter, Depends, Header, Query, Response, status

from app.core.database import get_database
from app.core.dependencies import TenantContext, require_permission
from app.modules.payments.schemas import (
    PaymentCreateRequest,
    PaymentOut,
    PaymentVerifyRequest,
)
from app.modules.payments.service import PaymentService

router = APIRouter(prefix="/payments", tags=["Payments"])


@router.post("", response_model=PaymentOut, status_code=status.HTTP_201_CREATED)
async def record_payment(
    payload: PaymentCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: TenantContext = Depends(require_permission("payments:record")),
) -> dict:
    return await PaymentService(get_database()).record_payment(
        ctx, payload, idempotency_key=idempotency_key
    )


@router.get("", response_model=list[PaymentOut])
async def list_payments(
    sale_id: str | None = Query(default=None),
    verification_status: str | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("payments:read")),
) -> list[dict]:
    return await PaymentService(get_database()).list_payments(
        ctx, sale_id=sale_id, verification_status=verification_status
    )


@router.post("/{payment_id}/verify", response_model=PaymentOut)
async def verify_payment(
    payment_id: str,
    payload: PaymentVerifyRequest,
    ctx: TenantContext = Depends(require_permission("payments:verify")),
) -> dict:
    return await PaymentService(get_database()).verify_payment(ctx, payment_id, payload)


@router.get("/{payment_id}/receipt.pdf")
async def download_payment_receipt_pdf(
    payment_id: str,
    ctx: TenantContext = Depends(require_permission("payments:read")),
) -> Response:
    pdf_bytes = await PaymentService(get_database()).get_receipt_pdf(ctx, payment_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="receipt-{payment_id}.pdf"'},
    )
