from fastapi import APIRouter, Depends, Header, Response, status

from app.core.database import get_database
from app.core.dependencies import TenantContext, require_permission
from app.modules.sales.schemas import (
    QuotationCreateRequest,
    QuotationOut,
    SaleCancelRequest,
    SaleCreateRequest,
    SaleDeliverRequest,
    SaleOut,
)
from app.modules.sales.service import SalesService

quotations_router = APIRouter(prefix="/quotations", tags=["Quotations"])
sales_router = APIRouter(prefix="/sales", tags=["Sales"])


@quotations_router.post("", response_model=QuotationOut, status_code=status.HTTP_201_CREATED)
async def create_quotation(
    payload: QuotationCreateRequest,
    ctx: TenantContext = Depends(require_permission("sales:create")),
) -> dict:
    return await SalesService(get_database()).create_quotation(ctx, payload)


@quotations_router.get("", response_model=list[QuotationOut])
async def list_quotations(
    ctx: TenantContext = Depends(require_permission("sales:read")),
) -> list[dict]:
    return await SalesService(get_database()).list_quotations(ctx)


@quotations_router.get("/{quotation_id}/pdf")
async def download_quotation_pdf(
    quotation_id: str,
    ctx: TenantContext = Depends(require_permission("sales:read")),
) -> Response:
    pdf_bytes = await SalesService(get_database()).get_quotation_pdf(ctx, quotation_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="quotation-{quotation_id}.pdf"'},
    )


@sales_router.post("", response_model=SaleOut, status_code=status.HTTP_201_CREATED)
async def create_sale(
    payload: SaleCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: TenantContext = Depends(require_permission("sales:create")),
) -> dict:
    return await SalesService(get_database()).create_sale(
        ctx, payload, idempotency_key=idempotency_key
    )


@sales_router.get("", response_model=list[SaleOut])
async def list_sales(
    ctx: TenantContext = Depends(require_permission("sales:read")),
) -> list[dict]:
    return await SalesService(get_database()).list_sales(ctx)


@sales_router.post("/{sale_id}/deliver", response_model=SaleOut)
async def deliver_sale(
    sale_id: str,
    payload: SaleDeliverRequest,
    ctx: TenantContext = Depends(require_permission("sales:deliver")),
) -> dict:
    return await SalesService(get_database()).deliver_sale(ctx, sale_id, payload)


@sales_router.post("/{sale_id}/cancel", response_model=SaleOut)
async def cancel_sale(
    sale_id: str,
    payload: SaleCancelRequest,
    ctx: TenantContext = Depends(require_permission("sales:cancel")),
) -> dict:
    return await SalesService(get_database()).cancel_sale(ctx, sale_id, payload)


@sales_router.get("/{sale_id}/invoice.pdf")
async def download_sale_bill_pdf(
    sale_id: str,
    ctx: TenantContext = Depends(require_permission("sales:read")),
) -> Response:
    pdf_bytes = await SalesService(get_database()).get_sale_bill_pdf(ctx, sale_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="sale-summary-{sale_id}.pdf"'},
    )
